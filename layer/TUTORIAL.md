<!-- markdownlint-disable MD041 -->
<p align="left"><img src="https://vulkan.lunarg.com/img/NewLunarGLogoBlack.png" alt="LunarG" width=263 height=113 /></p>
<p align="left">Copyright © 2015-2022 LunarG, Inc.</p>

[![Creative Commons][3]][4]

[3]: https://i.creativecommons.org/l/by-nd/4.0/88x31.png "Creative Commons License"
[4]: https://creativecommons.org/licenses/by-nd/4.0/

<p align="center"><img src="./images/logo.png" width=400 /></p>

# VK\_LAYER\_KHRONOS\_profiles

## Overview

### Vulkan capabilities test coverage with the Khronos Profiles Layer
The Khronos Profiles Layer helps test across a wide range of hardware capabilities without requiring a physical copy of every device. It can be applied without modifying any application binaries, and in a fully automated fashion. The *Profiles layer* is a Vulkan layer that can override the values returned by your application's queries of the GPU. Profiles layer uses a JSON text configuration file to make your application see a different driver/GPU than is actually in your system. This capability is useful to verify that your application both a) properly queries the limits from Vulkan, and b) obeys those limits.

The *Profiles layer* is available pre-built in the [Vulkan SDK](https://www.lunarg.com/vulkan-sdk/), and continues to evolve. It works for all Vulkan platforms (Linux, Windows, macOS, and Android). The *Profiles layer* can be enabled and configured using the [Vulkan Configurator](https://vulkan.lunarg.com/doc/sdk/latest/windows/vkconfig.html) included with the Vulkan SDK.

The role of the *Profiles layer* is to "simulate" a Vulkan implementation by modifying the features and resources of a more-capable implementation. The *Profiles layer* does not add capabilities to your existing Vulkan implementation by "emulating" additional capabilities with software; e.g. the *Profiles layer* cannot add geometry shader capability to an actual device that doesn't already provide it. Also, the Profiles layer does not "enforce" the features being simulated. You can use the Validation Layer in conjunction with the Profiles Layer to identify where your application is not adhering to the features being simulated by the Profiles Layer.

## Configuring the Profiles Layer

For an overview of how to configure layers, refer to the [Layers Overview and Configuration](https://vulkan.lunarg.com/doc/sdk/latest/windows/layer_configuration.html) document.

The Profiles Layer settings are documented in detail in the
[VK_LAYER_KHRONOS_profiless](https://vulkan.lunarg.com/doc/sdk/latest/windows/profiles_layer.html#user-content-layer-details) document.

The Profiles Layer can also be enabled and configured using *Vulkan Configurator*. See the [*Vulkan Configurator*](https://vulkan.lunarg.com/doc/sdk/latest/windows/vkconfig.html) documentation for more information.

### Using the Profiles layer with Vulkan Configurator
The *Profiles Layer* can be controlled using environment variables or more intuitively using the *Vulkan Configurator* GUI application.

![Vulkan Configurator](https://github.com/KhronosGroup/Vulkan-Profiles/blob/main/images/vkconfig.png)
*The built-in Portability layers configurations in Vulkan Configurator using the Validation and the Profiles layers*

The *Portability* layers configuration in *Vulkan Configurator* checks that a Vulkan application follows the requirements of a *Vulkan Profile*. This layers configuration relies on the *Vulkan Profiles* layer to override the Vulkan device capabilities and the *Vulkan Validation Layer* to check that the Vulkan application doesn't rely on capabilities not supported by the selected profile.

The input to the *Profiles layer* is a profiles file that is using the flexible JSON syntax. The profiles file format is defined by a formal JSON schema, so any profiles file may be verified to be correct using freely available JSON validators. Examination of the schema file reveals the extent of parameters that are available for configuration.

To use the Profiles Layer Vulkan version 1.1 is required.

Example of a *Profiles layer* JSON profiles file: [VP_LUNARG_test_structure_simple.json](https://github.com/KhronosGroup/Vulkan-Profiles/blob/main/profiles/test/data/VP_LUNARG_test_structure_simple.json)

### Android
To enable, use a system property with the path of the profiles file to load:
```
adb shell setprop debug.vulkan.khronos_profiles.profile_file <path/to/profiles/JSON/file>
```

Optional: use system properties to enable debugging output and exit-on-error:
```
adb shell setprop debug.vulkan.khronos_profiles.debug_reports DEBUG_REPORT_DEBUG_BIT
adb shell setprop debug.vulkan.khronos_profiles.debug_fail_on_error true
```

#### Settings File
Layer options may also be specified through a layer settings file on Android using the `debug.vulkan.khronos_profiles.settings_path` system property.
```
adb shell setprop debug.vulkan.khronos_profiles.settings_path </path/to/vk_layer_settings.txt>
```

## Technical Details

The *Profiles Layer* is a Vulkan layer that can modify the results of Vulkan PhysicalDevice queries based on a profiles file (JSON format), thus simulating some of the capabilities of a device by overriding the capabilities of the actual device under test.

Please note that this device simulation layer "simulates", rather than "emulates".
By that we mean that the layer cannot add emulated capabilities that do not already exist in the system's underlying actual device.
The *Profiles layer* will not enable a less-capable device to emulate a more-capable device.

Application code can be tested to verify it responds correctly to the capabilities reported by the simulated device.
That could include:
* Properly querying the capabilities of the device.
* Properly complying with the limits reported from the device.
* Verifying all necessary capabilities are reported present, rather than assuming they are available.
* Exercising fall-back code paths, if optional capabilities are not available.

The `fail_on_error` option can be used to make sure the device supports the requested capabilities. 
In this case if an application erroneously attempts to overcommit a resource, or use a disabled feature, the Profiles layer will return `VK_ERROR_INITIALIZATION_FAILED` from `vkEnumeratePhysicalDevices()`.

The *Profiles layer* will work together with other Vulkan layers, such as the Validation layer.
When configuring the order of the layers, the Profiles layer should be "last";
i.e.: closest to the driver, furthest from the application.
That allows the Validation layer to see the results of the Profiles layer, and enable Validation to flag incorrect API usage beyond the simulated capabilities.

If you find issues, please report to [Khronos' Vulkan-Profiles GitHub repository](https://github.com/KhronosGroup/Vulkan-Profiles/issues).

### Profiles Layer operation and profiles file
At application startup, during `vkEnumeratePhysicalDevices()`, the *Profiles layer* initializes its internal tables from the actual physical device in the system, then loads the profiles file, which specifies override values to apply to those internal tables.

JSON file formats consumed by the Profiles layer are specified by the following [JSON schemas](https://schema.khronos.org/vulkan/).

The schema permits additional top-level sections to be optionally included in profiles files;
any additional top-level sections will be ignored by the *Profiles layer*.

The schemas define basic range checking for common Vulkan data types, but they cannot detect whether a particular profile is illogical.
If a profile defines capabilities beyond what the actual device is natively capable of providing and the `fail_on_error` option is not used, the results are undefined.
The *Profiles layer* has some simple checking of profile values and writes debug messages (if enabled) for values that are incompatible with the capabilities of the actual device.

This version of the Profiles layer currently supports Vulkan v1.3 and below including all Vulkan extensions.
If the application requests an unsupported version of the Vulkan API, the Profiles layer will emit an error message.

When a Vulkan extension gets promoted so can the structures it defines. It is invalid for a profile to specify a structure and its promoted version at the same time.
In this case the Profiles layer will use the promoted version of the structure and emit a warning.

A capability block of a profile may define a `depends` condition, see [Capability block conditions](../OVERVIEW.md#capability-block-conditions).
The *Profiles layer* loads the capability blocks of a profile without a `depends` condition first, then evaluates the `depends` condition of the other capability blocks against the simulated device: the actual device capabilities overridden by the capability blocks already loaded.
The Vulkan versions of the condition are evaluated with the simulated API version, the extensions with the simulated device extensions when extensions are simulated, otherwise with the actual device extensions, and the features with the simulated device features.
A capability block is only loaded when its `depends` condition is satisfied.

The `default_feature_values` and `default_property_values` settings select the values of the features and properties the loaded profiles don't define.
By default, the *Profiles layer* reports the actual device values.
With `DEFAULT_FEATURE_VALUES_SPECIFICATION` and `DEFAULT_PROPERTY_VALUES_SPECIFICATION`, it reports the requirements of the Vulkan specification instead: the features and properties required by the simulated API version and the simulated device extensions, including the requirements conditioned on a feature, e.g. the tessellation limits are 0 when `tessellationShader` isn't supported.
The other features are reported unsupported, and the properties without a required value, e.g. `deviceID` or `timestampPeriod`, keep the actual device values.
These requirements are generated from the Vulkan specification data of the `vkprofiles` tool.

With the `SIMULATE_FORMATS_BIT` capability, the `default_format_values` setting selects the format features of the formats the loaded profiles don't define.
By default, with `DEFAULT_FORMAT_VALUES_UNSUPPORTED`, these formats are reported unsupported, and the actual device formats are reported when the loaded profiles define no format.
With `DEFAULT_FORMAT_VALUES_SPECIFICATION`, the *Profiles layer* reports the format features required by the Vulkan specification for the simulated API version, and the other formats unsupported.

## Layer Options

The options for this layer are specified in `VkLayer_khronos_profiles.json`. The option details are in [profiles_layer.html](https://vulkan.lunarg.com/doc/sdk/latest/windows/profiles_layer.html).
