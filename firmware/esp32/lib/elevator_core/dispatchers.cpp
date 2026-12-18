#include "dispatchers.h"

#include "fcfs.h"
#include "scan.h"

namespace elevator {

namespace {
FcfsDispatcher g_fcfs;
ScanDispatcher g_scan;
}  // namespace

Dispatcher* dispatcher_for(Algorithm algorithm) {
    switch (algorithm) {
        case Algorithm::Fcfs: return &g_fcfs;
        case Algorithm::Scan: return &g_scan;
    }
    return nullptr;
}

}  // namespace elevator
