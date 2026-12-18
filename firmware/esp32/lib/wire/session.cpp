#include "session.h"

#include <cstdarg>
#include <cstdio>

namespace elevator {

Session::Session(MessageReader& reader, Model& model, Settings& settings, DispatcherSource source,
                 LogFn log)
    : reader_(reader), model_(model), settings_(settings), source_(source), log_(log) {}

std::size_t Session::on_line(const char* line, std::size_t len, char* out, std::size_t capacity) {
    const ReadStatus status = reader_.read(line, len);
    if (!reader_.classified()) {
        dropped("%s", to_string(status));
        spoil_group();
        return 0;
    }
    switch (reader_.kind()) {
        case LineKind::SimulationConfig:
            on_config(status);
            return 0;
        case LineKind::ElevatorState:
            on_state(status);
            return 0;
        case LineKind::Request:
            return on_request(status, out, capacity);
    }
    return 0;
}

void Session::on_line_too_long() {
    dropped("%s", to_string(ReadStatus::LineTooLong));
    spoil_group();
}

void Session::reset() {
    model_.reset();
    dispatcher_ = nullptr;
    clear_group();
}

void Session::on_config(ReadStatus status) {
    reset();  // a refused config must not leave a stale model (FR-003)
    if (status != ReadStatus::Ok) {
        dropped(status == ReadStatus::OverLimits ? "config over limits: %s" : "config refused: %s",
                reader_.field());
        return;
    }
    Dispatcher* const dispatcher = source_(settings_.algorithm);
    if (dispatcher == nullptr) {
        dropped("algorithm %s is not in this build", to_string(settings_.algorithm));
        return;
    }
    model_.configure(reader_.config(), settings_.algorithm, settings_.alpha);
    settings_.pending = false;
    dispatcher_ = dispatcher;
    dispatcher_->configure(model_);
    char text[96];
    std::snprintf(text, sizeof text, "configured: %d elevators, algo=%s alpha=%.17g",
                  model_.elevator_count, to_string(model_.algorithm), model_.alpha);
    log(text);
}

void Session::on_state(ReadStatus status) {
    if (!model_.configured) {
        dropped("not configured");
        return;
    }
    collecting_ = true;
    if (status != ReadStatus::Ok) {
        if (status == ReadStatus::IdTooLong) {
            dropped("%s", to_string(status));
        } else {
            dropped("state refused: %s", reader_.field());
        }
        invalid_ = true;
        return;
    }
    const ElevatorStateIn& state = reader_.state();
    const int index = model_.index_of(state.elevator_id);
    if (index < 0) {
        dropped("unknown elevator %s", state.elevator_id);
        invalid_ = true;
        return;
    }
    if (seen_[index]) {
        if (!group_complete() && !invalid_) {
            dropped("duplicate state %s", state.elevator_id);
            invalid_ = true;
            return;
        }
        clear_group();  // the Request of the previous group was lost: a new group starts here
        collecting_ = true;
    }
    states_[index] = state;
    seen_[index] = true;
    ++seen_count_;
}

std::size_t Session::on_request(ReadStatus status, char* out, std::size_t capacity) {
    if (!model_.configured) {
        dropped("not configured");
        return 0;
    }
    const bool usable = collecting_ && !invalid_ && group_complete();
    clear_group();  // whatever happens next, these states are used up
    if (status != ReadStatus::Ok) {
        if (status == ReadStatus::IdTooLong) {
            dropped("%s", to_string(status));
        } else {
            dropped("request refused: %s", reader_.field());
        }
        return 0;
    }
    if (!usable) {
        dropped("missing states");
        return 0;
    }
    const RequestIn& request = reader_.request();
    int chosen = -1;
    switch (dispatcher_->assign(request, states_, model_.elevator_count, &chosen)) {
        case AssignStatus::Ok:
            return write_response(request.request_id, model_.elevators[chosen].id, out, capacity);
        case AssignStatus::NotConfigured:
            dropped("not configured");
            break;
        case AssignStatus::StatesMismatch:
            dropped("missing states");
            break;
        case AssignStatus::NoElevator:
            dropped("no elevator serves %ld->%ld", static_cast<long>(request.src),
                    static_cast<long>(request.dst));
            break;
        case AssignStatus::SameFloor:
            dropped("src equals dst");
            break;
        case AssignStatus::NoPlan:
            dropped("no plan");
            break;
        case AssignStatus::NotFinite:
            dropped("score not finite");
            break;
    }
    return 0;
}

void Session::clear_group() {
    for (bool& seen : seen_) seen = false;
    seen_count_ = 0;
    collecting_ = false;
    invalid_ = false;
}

void Session::spoil_group() {
    if (collecting_) invalid_ = true;
}

void Session::dropped(const char* format, ...) {
    if (log_ == nullptr) return;
    char text[128] = "dropped: ";
    constexpr std::size_t kPrefix = sizeof "dropped: " - 1;
    va_list args;
    va_start(args, format);
    std::vsnprintf(text + kPrefix, sizeof text - kPrefix, format, args);
    va_end(args);
    for (char* c = text; *c != '\0'; ++c) {  // an id from the client must not forge log lines
        const unsigned char byte = static_cast<unsigned char>(*c);
        if (byte < 0x20 || byte == 0x7F) *c = '?';
    }
    log_(text);
}

void Session::log(const char* text) const {
    if (log_ != nullptr) log_(text);
}

}  // namespace elevator
