/*
 * Copyright (C) 2026 Valve Corporation
 * Copyright (C) 2026 LunarG, Inc.
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

// DO NOT MERGE: this file deliberately fails CI, differently on each platform,
// to test how CI results are reported.

#include <gtest/gtest.h>

#if defined(__APPLE__)
#error "DO NOT MERGE: deliberate macOS build failure, to test CI reporting"
#endif

TEST(CIReporting, FailsOnlyOnDesktopLinux) {
// Android also defines __linux__
#if defined(__linux__) && !defined(__ANDROID__)
    FAIL() << "DO NOT MERGE: deliberate Linux test failure, to test CI reporting";
#else
    SUCCEED();
#endif
}
