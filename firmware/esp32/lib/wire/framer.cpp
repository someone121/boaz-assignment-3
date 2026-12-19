// Line framer (feature 006). See framer.h.
#include "framer.h"

namespace elevator {

void LineFramer::feed(const char* data, std::size_t len, LineSink& sink) {
    for (std::size_t i = 0; i < len; ++i) {
        const char c = data[i];
        if (c == '\n') {
            end_line(sink);
            continue;
        }
        if (discarding_) continue;
        if (len_ == kCapacity) {
            // Over the limit even if the next byte were the "\n": drop the rest of this line.
            discarding_ = true;
            len_ = 0;
            sink.on_line_too_long();
            continue;
        }
        buffer_[len_++] = c;
    }
}

void LineFramer::reset() {
    len_ = 0;
    discarding_ = false;
}

void LineFramer::end_line(LineSink& sink) {
    if (discarding_) {
        discarding_ = false;
        return;
    }
    std::size_t line_len = len_;
    if (line_len > 0 && buffer_[line_len - 1] == '\r') --line_len;
    len_ = 0;
    if (line_len == 0) return;
    if (line_len > static_cast<std::size_t>(MAX_LINE_BYTES)) {
        sink.on_line_too_long();
        return;
    }
    buffer_[line_len] = '\0';
    sink.on_line(buffer_, line_len);
}

}  // namespace elevator
