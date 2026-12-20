// A writer into a fixed buffer that always keeps room for the terminator (feature 006).
// Used by the number quoting pass and by the Response writer; no heap.
#pragma once

#include <cstddef>
#include <cstring>

namespace elevator {

/// Appends bytes to out[0, capacity); every put fails (and writes nothing) when the
/// bytes plus a terminator would not fit.
class BoundedWriter {
public:
    BoundedWriter(char* out, std::size_t capacity) : out_(out), capacity_(capacity) {}

    bool put(char c) {
        if (len_ + 1 >= capacity_) return false;
        out_[len_++] = c;
        return true;
    }

    bool put(const char* text, std::size_t len) {
        if (len_ + len + 1 > capacity_) return false;
        std::memcpy(out_ + len_, text, len);
        len_ += len;
        return true;
    }

    bool put(const char* text) { return put(text, std::strlen(text)); }

    /// Terminates the text and returns its length (capacity must be at least 1).
    std::size_t finish() {
        out_[len_] = '\0';
        return len_;
    }

private:
    char* out_;
    std::size_t capacity_;
    std::size_t len_ = 0;
};

}  // namespace elevator
