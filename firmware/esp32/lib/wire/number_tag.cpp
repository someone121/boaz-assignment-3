// Number quoting before ArduinoJson (feature 006, research R2). See number_tag.h.
#include "number_tag.h"

#include <cstring>

namespace elevator {

namespace {

bool is_digit(char c) { return c >= '0' && c <= '9'; }

bool is_letter(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }

// Characters that can appear in a number token; '+' and '.' are included so that a
// malformed token such as +1 or .5 is caught here as a whole, not left half-copied.
bool is_number_char(char c) {
    return is_digit(c) || c == '-' || c == '+' || c == '.' || c == 'e' || c == 'E';
}

bool is_number_start(char c) { return is_digit(c) || c == '-' || c == '+' || c == '.'; }

bool is_literal(const char* word, std::size_t len) {
    return (len == 4 && std::memcmp(word, "true", 4) == 0) ||
           (len == 5 && std::memcmp(word, "false", 5) == 0) ||
           (len == 4 && std::memcmp(word, "null", 4) == 0);
}

// Appends to a bounded buffer, always keeping room for the terminator.
class Writer {
public:
    Writer(char* out, std::size_t capacity) : out_(out), capacity_(capacity) {}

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

    std::size_t finish() {
        out_[len_] = '\0';
        return len_;
    }

private:
    char* out_;
    std::size_t capacity_;
    std::size_t len_ = 0;
};

std::size_t skip_digits(const char* text, std::size_t i, std::size_t len) {
    while (i < len && is_digit(text[i])) ++i;
    return i;
}

}  // namespace

bool is_json_number(const char* text, std::size_t len) {
    std::size_t i = 0;
    if (i < len && text[i] == '-') ++i;
    if (i >= len) return false;
    if (text[i] == '0') {
        ++i;
    } else if (text[i] >= '1' && text[i] <= '9') {
        i = skip_digits(text, i, len);
    } else {
        return false;
    }
    if (i < len && text[i] == '.') {
        const std::size_t fraction = ++i;
        i = skip_digits(text, i, len);
        if (i == fraction) return false;
    }
    if (i < len && (text[i] == 'e' || text[i] == 'E')) {
        ++i;
        if (i < len && (text[i] == '+' || text[i] == '-')) ++i;
        const std::size_t exponent = i;
        i = skip_digits(text, i, len);
        if (i == exponent) return false;
    }
    return i == len;
}

QuoteStatus quote_numbers(const char* in, std::size_t in_len, char* out, std::size_t out_capacity,
                          std::size_t* out_len) {
    if (out_capacity == 0) return QuoteStatus::TooLong;
    Writer writer(out, out_capacity);
    bool in_string = false;
    std::size_t i = 0;
    while (i < in_len) {
        const char c = in[i];
        // A NUL would silently cut the line short for every C-string reader after this one;
        // raw control bytes are not valid JSON anywhere, so the line is refused.
        if (c == '\0') return QuoteStatus::BadNumber;
        if (in_string) {
            if (!writer.put(c)) return QuoteStatus::TooLong;
            if (c == '\\' && i + 1 < in_len) {
                if (in[i + 1] == '\0') return QuoteStatus::BadNumber;
                if (!writer.put(in[i + 1])) return QuoteStatus::TooLong;
                i += 2;
                continue;
            }
            if (c == '"') in_string = false;
            ++i;
        } else if (c == '"') {
            if (!writer.put(c)) return QuoteStatus::TooLong;
            in_string = true;
            ++i;
        } else if (is_number_start(c)) {
            const std::size_t start = i;
            while (i < in_len && is_number_char(in[i])) ++i;
            if (!is_json_number(in + start, i - start)) return QuoteStatus::BadNumber;
            if (!writer.put('"') || !writer.put(in + start, i - start) || !writer.put('"')) {
                return QuoteStatus::TooLong;
            }
        } else if (is_letter(c)) {
            const std::size_t start = i;
            while (i < in_len && is_letter(in[i])) ++i;
            if (!is_literal(in + start, i - start)) return QuoteStatus::BadNumber;
            if (!writer.put(in + start, i - start)) return QuoteStatus::TooLong;
        } else {
            if (!writer.put(c)) return QuoteStatus::TooLong;
            ++i;
        }
    }
    *out_len = writer.finish();
    return QuoteStatus::Ok;
}

}  // namespace elevator
