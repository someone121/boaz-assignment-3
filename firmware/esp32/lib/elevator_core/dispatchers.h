// The algorithms of this build (feature 006; counterpart of dispatch/registry.py).
#pragma once

#include "dispatcher.h"

namespace elevator {

/// The one static dispatcher of each algorithm; nullptr for an unknown value.
Dispatcher* dispatcher_for(Algorithm algorithm);

}  // namespace elevator
