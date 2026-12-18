#include "dispatchers.h"

#include "fcfs.h"

namespace elevator {

namespace {
FcfsDispatcher g_fcfs;
}  // namespace

Dispatcher* dispatcher_for(Algorithm algorithm) {
    switch (algorithm) {
        case Algorithm::Fcfs: return &g_fcfs;
    }
    return nullptr;
}

}  // namespace elevator
