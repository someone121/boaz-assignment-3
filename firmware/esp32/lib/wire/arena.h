// Static arena behind ArduinoJson (feature 006, research R2 and R5).
//
// ArduinoJson v7 allocates from the heap by default. The board gives each line's
// JsonDocument this allocator instead: a bump allocator over a fixed buffer, reset
// before every line. When the buffer is full it returns nullptr, ArduinoJson reports
// NoMemory, and the line is dropped; nothing is ever taken from the heap.
#pragma once

#include <ArduinoJson.h>

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace elevator {

class ArenaAllocator : public ArduinoJson::Allocator {
public:
    /// buffer must be aligned to alignof(std::max_align_t) and outlive the allocator.
    ArenaAllocator(void* buffer, std::size_t size)
        : base_(static_cast<unsigned char*>(buffer)), size_(size) {}

    /// Forgets every block; call only when no document uses the arena.
    void reset() {
        used_ = 0;
        last_ = nullptr;
    }

    void* allocate(std::size_t size) override {
        const std::size_t start = align_up(used_);
        if (start > size_ || size_ - start < kHeader || size_ - start - kHeader < size) return nullptr;
        unsigned char* block = base_ + start + kHeader;
        std::memcpy(block - kHeader, &size, sizeof size);
        used_ = start + kHeader + size;
        last_ = block;
        return block;
    }

    /// Only the newest block is given back (ArduinoJson discards a just-built string that
    /// turns out to be a duplicate); anything older is released at reset().
    void deallocate(void* ptr) override {
        if (ptr != nullptr && ptr == last_) {
            used_ = static_cast<std::size_t>(last_ - base_) - kHeader;
            last_ = nullptr;
        }
    }

    void* reallocate(void* ptr, std::size_t new_size) override {
        if (ptr == nullptr) return allocate(new_size);
        unsigned char* block = static_cast<unsigned char*>(ptr);
        std::size_t old_size = 0;
        std::memcpy(&old_size, block - kHeader, sizeof old_size);
        const std::size_t offset = static_cast<std::size_t>(block - base_);
        if (block == last_) {  // the newest block grows or shrinks in place
            if (size_ - offset < new_size) return nullptr;
            std::memcpy(block - kHeader, &new_size, sizeof new_size);
            used_ = offset + new_size;
            return block;
        }
        if (new_size <= old_size) {  // an older block can always shrink in place
            std::memcpy(block - kHeader, &new_size, sizeof new_size);
            return block;
        }
        void* moved = allocate(new_size);
        if (moved == nullptr) return nullptr;
        std::memcpy(moved, block, old_size);
        return moved;
    }

    std::size_t used() const { return used_; }

private:
    static constexpr std::size_t kHeader = alignof(std::max_align_t);  // holds the block size

    static std::size_t align_up(std::size_t n) { return (n + kHeader - 1) / kHeader * kHeader; }

    unsigned char* base_;
    std::size_t size_;
    std::size_t used_ = 0;
    unsigned char* last_ = nullptr;
};

}  // namespace elevator
