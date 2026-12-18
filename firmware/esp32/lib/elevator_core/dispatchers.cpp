#include "dispatchers.h"

#include "cost_insertion.h"
#include "fcfs.h"
#include "scan.h"

namespace elevator {

namespace {
FcfsDispatcher g_fcfs;
ScanDispatcher g_scan;
CostInsertionDispatcher g_cost_insertion;
}  // namespace

Dispatcher* dispatcher_for(Algorithm algorithm) {
    switch (algorithm) {
        case Algorithm::Fcfs: return &g_fcfs;
        case Algorithm::Scan: return &g_scan;
        case Algorithm::CostInsertion: return &g_cost_insertion;
    }
    return nullptr;
}

}  // namespace elevator
