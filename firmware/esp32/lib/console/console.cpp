#include "console.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace elevator {

namespace {

constexpr int kMaxWords = 3;  // one more than any command has, to notice extra words
constexpr std::size_t kWordBytes = 80;

const char* yes_no(bool value) { return value ? "yes" : "no"; }

bool is_space(char c) { return c == ' ' || c == '\t'; }

char lower(char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c; }

// Splits line into lower-case words (numbers do not change); returns how many, at most kMaxWords.
int split(const char* line, char words[kMaxWords][kWordBytes]) {
    int count = 0;
    while (count < kMaxWords) {
        while (is_space(*line)) ++line;
        if (*line == '\0') break;
        std::size_t len = 0;
        while (*line != '\0' && !is_space(*line)) {
            if (len + 1 < kWordBytes) words[count][len++] = lower(*line);
            ++line;
        }
        words[count++][len] = '\0';
    }
    return count;
}

bool stage_algo(const char* name, Settings& settings) {
    Algorithm algorithm;
    if (!algorithm_from_name(name, &algorithm)) return false;
    settings.stage_algorithm(algorithm);
    return true;
}

bool stage_alpha(const char* text, Settings& settings) {
    char* end = nullptr;
    const double value = std::strtod(text, &end);
    return end != text && *end == '\0' && settings.stage_alpha(value);
}

}  // namespace

void format_status(const Settings& settings, const BoardStatus& status, char* out, std::size_t capacity) {
    std::snprintf(out, capacity,
                  "algo=%s alpha=%.17g applied_algo=%s applied_alpha=%.17g pending=%s net=%s ssid=%s ip=%s "
                  "port=%d client=%s configured=%s",
                  to_string(settings.algorithm), settings.alpha, to_string(status.applied_algorithm),
                  status.applied_alpha, yes_no(settings.pending), status.net, status.ssid, status.ip,
                  status.port, yes_no(status.client), yes_no(status.configured));
}

bool run_command(const char* line, Settings& settings, const BoardStatus& status, char* reply,
                 std::size_t capacity) {
    static char words[kMaxWords][kWordBytes];
    const int count = split(line, words);
    reply[0] = '\0';
    if (count == 0) return false;
    const auto is = [](const char* word, const char* name) { return std::strcmp(word, name) == 0; };
    if (count == 1 && is(words[0], "show")) {
        format_status(settings, status, reply, capacity);
        return false;
    }
    if (count == 1 && is(words[0], "help")) {
        std::snprintf(reply, capacity,
                      "commands: show | algo fcfs|scan|costins | alpha <number >= 0> | help");
        return false;
    }
    if (is(words[0], "algo")) {
        if (count != 2 || !stage_algo(words[1], settings)) {
            std::snprintf(reply, capacity, "error: algo needs fcfs, scan or costins");
            return false;
        }
        std::snprintf(reply, capacity, "ok: algo=%s (applies at next SimulationConfig)",
                      to_string(settings.algorithm));
        return true;
    }
    if (is(words[0], "alpha")) {
        if (count != 2 || !stage_alpha(words[1], settings)) {
            std::snprintf(reply, capacity, "error: alpha needs a finite number >= 0");
            return false;
        }
        std::snprintf(reply, capacity, "ok: alpha=%.17g (applies at next SimulationConfig)", settings.alpha);
        return true;
    }
    std::snprintf(reply, capacity, "error: unknown command, try help");
    return false;
}

bool ConsoleInput::push(char c) {
    if (c == '\n') {
        if (too_long_) {
            buffer_[0] = '?';
            len_ = 1;
        }
        buffer_[len_] = '\0';
        len_ = 0;
        too_long_ = false;
        return true;
    }
    if (c == '\r') return false;
    if (len_ + 1 < kCapacity) {
        buffer_[len_++] = c;
    } else {
        too_long_ = true;
    }
    return false;
}

}  // namespace elevator
