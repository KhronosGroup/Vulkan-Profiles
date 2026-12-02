/*
 * Copyright (C) 2022-2026 Valve Corporation
 * Copyright (C) 2022-2026 LunarG, Inc.
 * Copyright (c) 2024 RasterGrid Kft.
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
 *
 * Author: Christophe Riccio <christophe@lunarg.com>
 */

#pragma once

#include <vulkan/layer/vk_layer_settings.hpp>
#include <memory>
#include <mutex>
#include <vector>
#include <string>

enum SimulateCapabilityBits {
    SIMULATE_API_VERSION_BIT = 1 << 0,
    SIMULATE_FEATURES_BIT = 1 << 1,
    SIMULATE_PROPERTIES_BIT = 1 << 2,
    SIMULATE_EXTENSIONS_BIT = 1 << 3,
    SIMULATE_FORMATS_BIT = 1 << 4,
    SIMULATE_QUEUE_FAMILY_PROPERTIES_BIT = 1 << 5,
    SIMULATE_VIDEO_CAPABILITIES_BIT = 1 << 6,
    SIMULATE_VIDEO_FORMATS_BIT = 1 << 7,
    SIMULATE_MAX_ENUM = 0x7FFFFFFF
};
typedef int SimulateCapabilityFlags;

enum DebugActionBits {
    DEBUG_ACTION_FILE_BIT = (1 << 0),
    DEBUG_ACTION_STDOUT_BIT = (1 << 1),
    DEBUG_ACTION_OUTPUT_BIT = (1 << 2),
    DEBUG_ACTION_BREAKPOINT_BIT = (1 << 3),
    DEBUG_ACTION_MAX_ENUM = 0x7FFFFFFF
};
typedef int DebugActionFlags;

static DebugActionFlags GetDebugActionFlags(const std::vector<std::string> &values) {
    DebugActionFlags result = 0;

    for (std::size_t i = 0, n = values.size(); i < n; ++i) {
        if (values[i] == "DEBUG_ACTION_FILE_BIT") {
            result |= DEBUG_ACTION_FILE_BIT;
        } else if (values[i] == "DEBUG_ACTION_STDOUT_BIT") {
            result |= DEBUG_ACTION_STDOUT_BIT;
        } else if (values[i] == "DEBUG_ACTION_OUTPUT_BIT") {
            result |= DEBUG_ACTION_OUTPUT_BIT;
        } else if (values[i] == "DEBUG_ACTION_BREAKPOINT_BIT") {
            result |= DEBUG_ACTION_BREAKPOINT_BIT;
        } else if (values[i] == "DEBUG_ACTION_MAX_ENUM") {
            result = DEBUG_ACTION_MAX_ENUM;
        }
    }

    return result;
}

static std::vector<std::string> GetDebugActionStrings(DebugActionFlags flags) {
    static const char *table[] = {
        "DEBUG_ACTION_FILE_BIT",
        "DEBUG_ACTION_STDOUT_BIT",
        "DEBUG_ACTION_OUTPUT_BIT",
        "DEBUG_ACTION_BREAKPOINT_BIT"
    };

    std::vector<std::string> result;

    for (std::size_t i = 0, n = std::size(table); i < n; ++i) {
        if (flags & (1 << i)) {
            result.push_back(table[i]);
        }
    }

    return result;
}

std::string GetDebugActionsLog(DebugActionFlags flags);

enum DebugReportBits {
    DEBUG_REPORT_NOTIFICATION_BIT = (1 << 0),
    DEBUG_REPORT_WARNING_BIT = (1 << 1),
    DEBUG_REPORT_ERROR_BIT = (1 << 2),
    DEBUG_REPORT_DEBUG_BIT = (1 << 3),
    DEBUG_REPORT_MAX_ENUM = 0x7FFFFFFF
};
typedef int DebugReportFlags;

static DebugReportFlags GetDebugReportFlags(const std::vector<std::string> &values) {
    DebugReportFlags result = 0;

    for (std::size_t i = 0, n = values.size(); i < n; ++i) {
        if (values[i] == "DEBUG_REPORT_NOTIFICATION_BIT") {
            result |= DEBUG_REPORT_NOTIFICATION_BIT;
        } else if (values[i] == "DEBUG_REPORT_WARNING_BIT") {
            result |= DEBUG_REPORT_WARNING_BIT;
        } else if (values[i] == "DEBUG_REPORT_ERROR_BIT") {
            result |= DEBUG_REPORT_ERROR_BIT;
        } else if (values[i] == "DEBUG_REPORT_DEBUG_BIT") {
            result |= DEBUG_REPORT_DEBUG_BIT;
        } else if (values[i] == "DEBUG_REPORT_MAX_ENUM") {
            result = DEBUG_REPORT_MAX_ENUM;
        }
    }

    return result;
}

enum DefaultFeatureValues {
    DEFAULT_FEATURE_VALUES_FALSE = 0,
    DEFAULT_FEATURE_VALUES_DEVICE,
    // The features required by the Vulkan specification for the profile Vulkan version and extensions, false otherwise
    DEFAULT_FEATURE_VALUES_SPECIFICATION
};

static DefaultFeatureValues GetDefaultFeatureValues(const std::string &value) {
    if (value == "DEFAULT_FEATURE_VALUES_FALSE") {
        return DEFAULT_FEATURE_VALUES_FALSE;
    } else if (value == "DEFAULT_FEATURE_VALUES_DEVICE") {
        return DEFAULT_FEATURE_VALUES_DEVICE;
    } else if (value == "DEFAULT_FEATURE_VALUES_SPECIFICATION") {
        return DEFAULT_FEATURE_VALUES_SPECIFICATION;
    }

    return DEFAULT_FEATURE_VALUES_DEVICE;
}

static std::string GetDefaultFeatureValuesString(DefaultFeatureValues value) {
    if (value == DEFAULT_FEATURE_VALUES_FALSE) {
        return "DEFAULT_FEATURE_VALUES_FALSE";
    } else if (value == DEFAULT_FEATURE_VALUES_DEVICE) {
        return "DEFAULT_FEATURE_VALUES_DEVICE";
    } else if (value == DEFAULT_FEATURE_VALUES_SPECIFICATION) {
        return "DEFAULT_FEATURE_VALUES_SPECIFICATION";
    }

    return "DEFAULT_FEATURE_VALUES_DEVICE";
}

enum DefaultPropertyValues {
    DEFAULT_PROPERTY_VALUES_DEVICE = 0,
    // The property values required by the Vulkan specification for the profile Vulkan version, extensions and simulated features,
    // the device values for the properties without a required value
    DEFAULT_PROPERTY_VALUES_SPECIFICATION
};

static DefaultPropertyValues GetDefaultPropertyValues(const std::string &value) {
    if (value == "DEFAULT_PROPERTY_VALUES_SPECIFICATION") {
        return DEFAULT_PROPERTY_VALUES_SPECIFICATION;
    }

    return DEFAULT_PROPERTY_VALUES_DEVICE;
}

static std::string GetDefaultPropertyValuesString(DefaultPropertyValues value) {
    if (value == DEFAULT_PROPERTY_VALUES_SPECIFICATION) {
        return "DEFAULT_PROPERTY_VALUES_SPECIFICATION";
    }

    return "DEFAULT_PROPERTY_VALUES_DEVICE";
}

enum DefaultFormatValues {
    // The formats the profiles don't define are unsupported, the device formats are reported when the profiles define no format
    DEFAULT_FORMAT_VALUES_UNSUPPORTED = 0,
    // The format features required by the Vulkan specification for the profile Vulkan version, the other formats the profiles
    // don't define are unsupported
    DEFAULT_FORMAT_VALUES_SPECIFICATION
};

static DefaultFormatValues GetDefaultFormatValues(const std::string &value) {
    if (value == "DEFAULT_FORMAT_VALUES_SPECIFICATION") {
        return DEFAULT_FORMAT_VALUES_SPECIFICATION;
    }

    return DEFAULT_FORMAT_VALUES_UNSUPPORTED;
}

static std::string GetDefaultFormatValuesString(DefaultFormatValues value) {
    if (value == DEFAULT_FORMAT_VALUES_SPECIFICATION) {
        return "DEFAULT_FORMAT_VALUES_SPECIFICATION";
    }

    return "DEFAULT_FORMAT_VALUES_UNSUPPORTED";
}

enum UnknownFeatureValues {
    UNKNOWN_FEATURE_VALUES_UNCHANGED = 0,
    UNKNOWN_FEATURE_VALUES_DEVICE
};

static UnknownFeatureValues GetUnknownFeatureValues(const std::string &value) {
    if (value == "UNKNOWN_FEATURE_VALUES_UNCHANGED") {
        return UNKNOWN_FEATURE_VALUES_UNCHANGED;
    } else if (value == "UNKNOWN_FEATURE_VALUES_DEVICE") {
        return UNKNOWN_FEATURE_VALUES_DEVICE;
    }

    return UNKNOWN_FEATURE_VALUES_UNCHANGED;
}

static std::string GetUnknownFeatureValuesString(UnknownFeatureValues value) {
    if (value == UNKNOWN_FEATURE_VALUES_UNCHANGED) {
        return "UNKNOWN_FEATURE_VALUES_UNCHANGED";
    } else if (value == UNKNOWN_FEATURE_VALUES_DEVICE) {
        return "UNKNOWN_FEATURE_VALUES_DEVICE";
    }

    return "UNKNOWN_FEATURE_VALUES_UNCHANGED";
}

// A VK_EXT_debug_utils messenger the layer messages are reported to
struct DebugUtilsMessenger {
    VkDebugUtilsMessengerEXT handle{VK_NULL_HANDLE};
    VkDebugUtilsMessageSeverityFlagsEXT message_severity{0};
    VkDebugUtilsMessageTypeFlagsEXT message_type{0};
    PFN_vkDebugUtilsMessengerCallbackEXT callback{nullptr};
    void *user_data{nullptr};
    // Messenger of VkInstanceCreateInfo::pNext, only active during vkCreateInstance and vkDestroyInstance
    bool instance{false};
};

struct ProfileLayerSettings {
    ~ProfileLayerSettings() {
        if (log.profiles_log_file != nullptr) {
            fclose(log.profiles_log_file);
            log.profiles_log_file = nullptr;
        }
    }

    struct Simulate {
        bool profile_emulation{true};
        std::string profile_file{};
        std::vector<std::string> profile_dirs;
        std::string profile_name{"${VP_DEFAULT}"};
        bool profile_validation{false};
        bool profile_cache{false};
        SimulateCapabilityFlags capabilities{SIMULATE_API_VERSION_BIT | SIMULATE_FEATURES_BIT | SIMULATE_PROPERTIES_BIT};
        DefaultFeatureValues default_feature_values{DEFAULT_FEATURE_VALUES_DEVICE};
        DefaultPropertyValues default_property_values{DEFAULT_PROPERTY_VALUES_DEVICE};
        DefaultFormatValues default_format_values{DEFAULT_FORMAT_VALUES_UNSUPPORTED};
        UnknownFeatureValues unknown_feature_values{UNKNOWN_FEATURE_VALUES_UNCHANGED};
        std::vector<std::string> exclude_device_extensions;
        std::vector<std::string> exclude_formats;
    } simulate;

    struct Log {
        DebugActionFlags debug_actions{DEBUG_ACTION_STDOUT_BIT};
        std::string debug_filename{"profiles_layer_log.txt"};
        bool debug_file_discard{true};
        DebugReportFlags debug_reports{DEBUG_REPORT_WARNING_BIT | DEBUG_REPORT_ERROR_BIT};
        bool debug_fail_on_error{false};
        FILE *profiles_log_file{nullptr};

        // As with the validation layer VK_DBG_LAYER_ACTION_DEFAULT, the default debug actions are only used when there is no
        // debug utils messenger, while explicitly set debug actions are also used when there are debug utils messengers
        bool debug_actions_default{true};

        std::mutex debug_utils_mutex;
        std::vector<DebugUtilsMessenger> debug_utils_messengers;
        // The VkDebugUtilsMessengerCreateInfoEXT of VkInstanceCreateInfo::pNext, activated again for vkDestroyInstance
        std::vector<VkDebugUtilsMessengerCreateInfoEXT> instance_debug_utils_messengers;
    } log;
};

void AddDebugUtilsMessenger(ProfileLayerSettings *layer_settings, const VkDebugUtilsMessengerCreateInfoEXT *pCreateInfo,
                            VkDebugUtilsMessengerEXT messenger, bool instance);

void RemoveDebugUtilsMessenger(ProfileLayerSettings *layer_settings, VkDebugUtilsMessengerEXT messenger);

void StoreInstanceDebugUtilsMessengers(ProfileLayerSettings *layer_settings, const VkInstanceCreateInfo *pCreateInfo);

// Activates the debug utils messengers of VkInstanceCreateInfo::pNext for the scope of vkCreateInstance or vkDestroyInstance
class InstanceDebugUtilsMessengersScope {
   public:
    explicit InstanceDebugUtilsMessengersScope(ProfileLayerSettings *layer_settings);
    ~InstanceDebugUtilsMessengersScope();

    InstanceDebugUtilsMessengersScope(const InstanceDebugUtilsMessengersScope &) = delete;
    InstanceDebugUtilsMessengersScope &operator=(const InstanceDebugUtilsMessengersScope &) = delete;

   private:
    ProfileLayerSettings *layer_settings_;
};

bool IsLogEnabled(ProfileLayerSettings *layer_settings, DebugReportBits report);

void InitProfilesLayerSettings(const VkInstanceCreateInfo *pCreateInfo, const VkAllocationCallbacks *pAllocator,
                               ProfileLayerSettings *layer_settings);

void WarnMissingFormatFeatures(ProfileLayerSettings* layer_settings, const char *device_name, const std::string &format_name,
                               const std::string &features,
                               VkFormatFeatureFlags profile_features, VkFormatFeatureFlags device_features);

void WarnMissingFormatFeatures2(ProfileLayerSettings *layer_settings, const char *device_name, const std::string &format_name,
                                const std::string &features,
                                VkFormatFeatureFlags2 profile_features, VkFormatFeatureFlags2 device_features);

void LogMessage(ProfileLayerSettings *layer_settings, DebugReportBits report, const char *message, ...);

void LogFlush(ProfileLayerSettings *layer_settings);

