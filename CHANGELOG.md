<!-- markdownlint-disable MD041 -->
<p align="left"><img src="https://vulkan.lunarg.com/img/NewLunarGLogoBlack.png" alt="LunarG" width="263" height="113" /></p>
<p align="left">Copyright © 2015-2026 LunarG, Inc.</p>

[![Creative Commons][3]][4]

[3]: https://i.creativecommons.org/l/by-nd/4.0/88x31.png "Creative Commons License"
[4]: https://creativecommons.org/licenses/by-nd/4.0/

<p align="center"><img src="./images/logo.png" width=400 /></p>

# Release Notes

## [Vulkan Profiles Tools 1.4.XXX](https://github.com/KhronosGroup/Vulkan-Profiles/tree/main) - February 2027

### Deprecation:
- Remove the `gen_profiles_file.py` and `gen_profiles_solution.py` Python scripts, deprecated in the September 2026 1.4.363 release, and their installation in the Vulkan SDK registry directory
  - `vkprofiles combine` replaces `gen_profiles_file.py`
  - `vkprofiles doc`, `vkprofiles library`, `vkprofiles schema` and `vkprofiles validate` replace `gen_profiles_solution.py`
- Remove the `gen_profiles_layer.py` and `gen_profiles_tests.py` Python scripts, only used by the legacy code path
- Remove the `--legacy` option of the `vkprofiles library`, `vkprofiles doc`, `vkprofiles layer` and `vkprofiles tests` commands: the outputs are always generated with VulkanObject
- Remove the Vulkan Profiles API library `VP_USE_OBJECT` define, deprecated in the September 2026 1.4.363 release
  - The `VpFunctions` object is now always required as the first parameter of every Vulkan Profiles API library function
  - Remove the `VkInstance` parameter of `vpGetPhysicalDeviceProfileSupport` and `vpGetPhysicalDeviceProfileVariantsSupport`
  - Instance-level video functions are loaded by `vpInitializeInstanceFunctions` or `vpCreateInstance`, or set with `VpFunctionsCreateInfo`

## [Vulkan Profiles Tools 1.4.370](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.370.0) - December 2026

### Features:
- Support the `depends` condition of capability blocks of the profiles schema 0.8.3 #1090
  - The capability block requirements only apply to the devices satisfying the `depends` condition, using the `vk.xml` `depends` expression syntax
  - Evaluate the `depends` condition on the physical device in the Vulkan Profiles API library and on the simulated device in the Profiles layer
  - Check the `depends` condition in `vkprofiles validate`, and report the instance extensions of capability blocks with a `depends` condition with `vkprofiles validate --analyse depends`
  - Keep the capability blocks with a `depends` condition separate in `vkprofiles transform` and `vkprofiles extract`
  - Extract the properties contradicting the Vulkan core requirements of the devices not supporting a capability the profile doesn't require into capability blocks with a `depends` condition with `vkprofiles transform --pull requirements depends`, used to generate the desktop and Android profiles
  - Add the Vulkan core requirements whose condition the profile doesn't satisfy, e.g. `pipelineProtectedAccess` for the Vulkan 1.4 devices supporting `protectedMemory`, to capability blocks with a `depends` condition with `vkprofiles transform --pull requirements depends`, unless a capability block with the same condition of a required profile already requires them
  - Strip the capabilities whose condition the profile doesn't satisfy, including the capability blocks with a `depends` condition, with `vkprofiles transform --strip depends`
  - Report the properties contradicting the value of the devices not supporting a capability the profile doesn't require with `vkprofiles validate --analyse depends`, and analyse the combined desktop baseline profiles with all the analysis checks before transforming them
  - Document the `depends` condition, and the checking of the GPUInfo.org device reports, in the Vulkan Profiles Tools whitepaper
  - Compare the capability blocks with the same `depends` condition with `vkprofiles combine --mode difference`
  - Combine the capability blocks with a `depends` condition by condition with `vkprofiles combine --mode union` and `--mode intersection`, the intersection also combining the requirements for the devices satisfying several conditions with the conjunction of the conditions
  - Evaluate a `depends` condition of the Profiles layer naming a structure promoted to a Vulkan version, or the `VkPhysicalDeviceVulkan<major><minor>Features` structure of this version, with the value the profile set in either structure
  - Require `VP_LUNARG_minimum_requirements_1_4` `pipelineProtectedAccess`, `lineWidthGranularity` and `shaderSignedZeroInfNanPreserveFloat16` with capability blocks with a `depends` condition
  - Require the `VP_LUNARG_minimum_requirements_1_0` to `VP_LUNARG_minimum_requirements_1_3` Vulkan core requirements of the devices supporting a capability the Vulkan version doesn't require, e.g. the tessellation limits with `tessellationShader` and the descriptor indexing features and limits with `descriptorIndexing`, with capability blocks with a `depends` condition, matching `vkprofiles transform --pull requirements depends`
  - List the capability blocks with a `depends` condition, their condition and their requirements in a "Conditional Requirements" section of the `vkprofiles doc` documentation
- Fix the known issues of the GPUInfo.org device reports with `vkprofiles validate --apply-workarounds`, in place or in copies written to the `--output` directory, each workaround having its own value
  - `driver-id`: set the `driverID` from the `driverName` for the drivers unknown to the device report exporter
  - `64-bit-strings`: convert to numbers the 64-bit integers written as strings
  - `flags-as-numbers`: convert to flag bit names the flags written as numbers
  - `enums-as-numbers`: convert to enum value names the extension enum values written as numbers
  - `null-arrays`: convert to empty arrays the pointer arrays that `vulkaninfo --json` writes as `"NULL"`
  - `unknown-extensions`: remove the extensions, structures and formats unknown to the Vulkan registry, such as the private extensions listed by `vulkaninfo --json` or the structures of the disabled `VK_KHR_portability_subset` extension
  - `undeclared-extension-structures`: remove the extension structures whose extension isn't declared in the capability block, including the extension name of a structure promoted to core, e.g. with the `KHR` suffix
  - `mismatching-aliases`: set the properties whose value differs between aliased structures to their least capable value, and with `mismatching-aliases-extra` the `exact` boolean properties to `false`
  - `unsupported-feature-properties`: set the properties of the unsupported features to their value for the devices not supporting the feature
- Set the Profiles layer features and properties the profiles don't define to the Vulkan specification requirements with the `DEFAULT_FEATURE_VALUES_SPECIFICATION` value of the `default_feature_values` setting and the new `default_property_values` setting
- Set the Profiles layer formats the profiles don't define to the Vulkan specification requirements with the new `default_format_values` setting
- Add the Vulkan core format requirements to the `vkprofiles` VulkanObject, pulled by `transform --pull requirements`, stripped by `transform --strip depends`, checked by `validate --analyse subcore` and kept by the `combine` intersections
- Pull the Vulkan core requirements without populating the members they don't set with their default value with `vkprofiles transform --pull requirements ignore-defaults`, keeping the requirements of the devices not supporting a feature and the requirements equal to the default value that `ignore-unsupported` skips
- Remove the features set to false, which a profile doesn't require, with `vkprofiles transform --strip false-features`

### Improvements:
- Generate `PROFILES_CORE.md`, the documentation of the `VP_LUNARG_minimum_requirements_1_x` profiles of the Vulkan core specification requirements
- Add `validate` analysis check to report unratified extensions in profiles files
- Add `transform --strip unratified` to remove all unratified extensions in profiles files
- Speed up profiles files schema validation by checking the profiles schema only once
- Rename the Profiles layer *Emulate a Vulkan Conformant Profile* preset to *Emulate a Desktop Profile*, using the `VP_LUNARG_desktop_baseline_2026` profile
- Add the Profiles layer *Emulate a Roadmap Profile* preset, using the `VP_KHR_roadmap_2022` profile
- Update the Profiles layer `exclude_device_extensions` setting list with all the device extensions of the Vulkan 1.4.368 headers
- Fix the Profiles layer warning of a profile written against a newer Vulkan Header than the layer, which read the schema patch version as the Vulkan Header version
- Generate the profiles schema 0.8.3, adding the `depends` property of capability blocks
- Remove the `vkprofiles schema` `--upgrade`, `--input` and `--format` options, used once to upgrade the published profiles schemas
- Use the Vulkan core requirement, or the least capable value when an input profile is below it, for the properties whose values `vkprofiles combine --mode union` and `--mode intersection` can't combine, instead of removing them

### Fixes:
- Report the formats and the format structures whose extension isn't declared with `vkprofiles validate --analyse extensions`, including the extension name of a format promoted to core, e.g. with the `EXT` suffix
- Remove the formats of the unratified extensions with `vkprofiles transform --strip unratified`, including the extension name of a format promoted to core
- Remove the feature and property structures, the formats and the format structures of the extensions `vkprofiles combine` removes, and keep a common extension in a `--mode difference` output when the capabilities it defines differ
- Merge the formats defined by several names, e.g. `VK_FORMAT_A4R4G4B4_UNORM_PACK16` and `VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT`, with `vkprofiles transform --strip duplication`
- Check the structure names as `vk.xml` defines them in `vkprofiles validate --analyse extensions`, `transform --strip unratified`, `combine` and the `undeclared-extension-structures` workaround: the extension name of a structure promoted to core, e.g. `VkPhysicalDeviceMultiviewFeaturesKHR`, and the structure of an extension promoted without it, e.g. `VkPhysicalDevice4444FormatsFeaturesEXT`, require their extension
- Check that the capability block defining a capability declares its extension in `vkprofiles validate --analyse extensions`, and declare it in the capability blocks with a `depends` condition of `vkprofiles combine`
- Fix `vkprofiles transform --pull aliases` adding the extension aliases of the structures, e.g. with the `KHR` suffix, to capability blocks not declaring the extension, and `VkFormatProperties3KHR` to Vulkan 1.3 profiles not declaring `VK_KHR_format_feature_flags2`
- Fix `vkprofiles transform --pull aliases` not expressing the formats a profile inherits from a required profile with a lower Vulkan version with the format structures of the profile Vulkan version, e.g. `VkFormatProperties3` for the `VP_LUNARG_minimum_requirements_1_3` formats inherited from `VP_LUNARG_minimum_requirements_1_0` and `VP_LUNARG_minimum_requirements_1_1`: they are added to the `<required profile>_to_vulkan<version>` transition block, like the inherited features and properties
- Fix `vkprofiles combine --mode intersection` keeping the extensions of the other input profiles when an input profile has no extensions
- Fix `vkprofiles validate` exiting with success when a profiles file fails the schema validation: the schema errors are reported at error level and the command fails, also when `--validate` is used by the other commands
- Fix `vkprofiles min-api-version evaluate` missing schemas when the Khronos-Schemas `vulkan` directory has more than 1,000 files: the schemas are listed with the GitHub Git Trees API and only the newest schema revision of each Vulkan header version is downloaded
- Fix the Profiles layer not synchronizing the core `VkPhysicalDeviceProtectedMemoryFeatures` and `VkPhysicalDeviceShaderDrawParametersFeatures` with `VkPhysicalDeviceVulkan11Features`, like the structures promoted from an extension
- Fix `vkprofiles doc` skipping the profiles with alternative capability blocks, such as `VP_KHR_roadmap_2024`, `VP_KHR_roadmap_2026` and `VP_ANDROID_vulkan_profile_2025`: their alternative capability blocks are listed in an "Alternative Requirements" section
- Fix the Profiles layer reporting the instance extensions of a profile as device extensions and failing to load the profile with `debug_fail_on_error`: the instance extensions are ignored with a warning, as the layer can't override them
- Fix the Vulkan Profiles API library rejecting the devices supporting a feature a profile sets to false, e.g. `protectedMemory` and `shaderInt64` of the `VP_LUNARG_desktop_baseline` profiles: `vkprofiles library --strip` removes the features set to false
- Fix the Profiles layer comparing the profile features to the simulated default values instead of the device features with `DEFAULT_FEATURE_VALUES_FALSE` and `DEFAULT_FEATURE_VALUES_SPECIFICATION`, reporting every feature of the profile as not supported by the device and refusing the device with `debug_fail_on_error` #1132
- Fix the Profiles layer refusing with `debug_fail_on_error` the devices supporting a feature a profile sets to false, the profile doesn't require the feature
- Fix the Profiles layer refusing with `debug_fail_on_error` the devices not supporting an extension of the profile without reporting the extension

### Profiles:
- Add VP_ANDROID_18_requirements profile
- Set the members of the structures required by each Vulkan version to their Vulkan core requirements in the Vulkan SDK `VP_LUNARG_minimum_requirements.json`, e.g. `false` for the features the Vulkan version doesn't require, so the Profiles layer sets them whatever its `default_feature_values` setting
- Add the generated `VP_LUNARG_desktop_baseline_2027` profile, MoltenVK is not supported, macOS support is limited to Mesa Vulkan drivers
- Replace the `optionals` of the Roadmap profiles with capability blocks with a `depends` condition: `VP_KHR_roadmap_2022` requires `pointSizeGranularity` when `largePoints` is supported and `lineWidthGranularity` when `wideLines` is supported, `VP_KHR_roadmap_2026` requires `pipelineProtectedAccess` when `protectedMemory` is supported

### Deprecation:
- The profile `optionals` list is deprecated in the profiles schema 0.8.3, replaced by the capability blocks with a `depends` condition
- `VK_KHR_portability_subset` support is deprecated
  - Remove the Profiles layer `VK_KHR_portability_subset` emulation, its `emulate_portability` and portability settings, and the *Emulate a Vulkan Portability Profile* preset

## [Vulkan Profiles Tools 1.4.363](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.363.0) - September 2026

### Features:
- Implement `VK_NO_PROTOTYPES` support #734
- Add `vkprofiles` executable which bundles the python scripts in a standalone executable
  - Add `convert` command to pull Vulkan requirements and aliases capabilities on JSON profiles
  - Add `validate` command and add profiles analysis to check semantics
  - Add `combine` `difference` mode, to output the differences across a set of Vulkan profiles

### Improvements:
- Improve profiles schema to support capabilities dynamic structures
- Optimize profiles schema to avoid duplicated values

### Bugfixes:
- Fix `combine` missing some structures, updated desktop profiles

### Deprecation:
- `gen_profiles_file.py` is deprecated and replaced by `vkprofiles combine` command
- `gen_profiles_solution.py` is deprecated and replaced by `vkprofiles doc`, `vkprofiles library`, `vkprofiles validate` commands
- Using the Vulkan Profiles API library without declaring #define VP_USE_OBJECT is deprecated
- Require Vulkan 1.1

## [Vulkan Profiles Tools 1.4.357](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.357.0) - July 2026

### Features:
- Add `profiles.py` python script, to pull dependent extensions into a source profiles file (ALPHA)
- Add the generated `VP_LUNARG_desktop_baseline_2026` profile

### Bugfixes:
- Fix profiles schema of generated profiles file with `gen_profiles_file.py` and using `--config`

## [Vulkan Profiles Tools 1.4.350](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.350.0) - May 2026

### Features:
- Add Vulkan 1.4 minimum requirements profile

### Bugfixes:
- Fix Vulkan Profiles library crash when checking capabilities of unsupported extensions

## [Vulkan Profiles Tools 1.4.341](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.341.0) - February 2026

### Features:
- Add VP_ANDROID_17_requirements and VP_ANDROID_vulkan_profile_2025 profiles
- Add Android Rebranded profiles

### Deprecation:
- Remove layer forced physical device, replaced by the Vulkan loader settings and Vulkan Configurator Vulkan Drivers tab

## [Vulkan Profiles Tools 1.4.335](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.335.0) - October 2025

### Improvements:
- Trivial Vulkan Header update release

## [Vulkan Profiles Tools 1.4.328](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.328.0) - October 2025

### Deprecation:
- Deprecate layer forced physical device, replaced by the Vulkan loader settings and Vulkan Configurator Vulkan Drivers tab

## [Vulkan Profiles Tools 1.4.321](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.321.0) - July 2025

### Bugfixes:
- Fix `timestampPeriod` in generated profile
- Fix `VkPhysicalDeviceVulkan14Properties` array size
- Fix invalid unknown variables

## [Vulkan Profiles Tools 1.4.313](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.313.0) - May 2025

### Improvements:
- Add layer support for `VK_EXT_host_image_copy`

### Bugfixes:
- Fix `VkBool32` limittypes

## [Vulkan Profiles Tools 1.4.304](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.4.304.0) - January 2025

### Improvements:
- Add video profiles support

## [Vulkan Profiles Tools 1.3.283](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.283.0) - May 2024

### Bugfixes:
- Fix use of vkGetPhysicalDeviceProperties that could not be externally loaded

### Deprecation:
- Remove `VP_LUNARG_desktop_baseline_XXXX` profiles from default generated library

## [Vulkan Profiles Tools 1.3.280](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.280.0) - March 2024

### Features:
- Force device selection is not BETA anymore
- Add Khronos Roadmap 2024 profile
- Add merge script JSON config file using the new `--config` argument
- Add BETA implementation of `VULKAN_PROFILES_OBJECT` API enabling providing external Vulkan functions

### Improvements:
- Split generated documentation in three differents files:
  - `PROFILES.md` for profiles in Vulkan-Headers
  - `PROFILES_ANDROID.md` for profiles for Android platform
  - `PROFILES_ALL.md` for all profiles in the repository
- Add `--config` to `gen_profiles_solution.py` to select the API library generation configuration `Debug` (with debug message) or `Release`
- Make `--output-library-src` optional, when missing only the header-only library will be generated
- Store all Desktop Baseline profiles in `VP_LUNARG_desktop_baseline.json`
- Update `VP_LUNARG_desktop_baseline_2022` and `VP_LUNARG_desktop_baseline_2023` to version 2 with support of ARC GPUs

### Bugfixes:
- Fix features, properties and formats not listed in generated profiles table documentation
- Fix merge script change of behavior with limit outputed when all profiles don't support a capability
- Fix 'not' limitype not handle correctly by merge script
- Fix `VP_LUNARG_desktop_baseline_2024` profile, tweaked incorrect input files, add latest drivers input profiles
- Fix merge script `sparseProperties` support
- Fix `VP_DEBUG_MESSAGE_CALLBACK`

### Deprecation:
- Remove `VP_LUNARG_desktop_baseline_2024.json`, `VP_LUNARG_desktop_baseline_2023.json` and `VP_LUNARG_desktop_baseline_2022.json`

## [Vulkan Profiles Tools 1.3.275](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.275.0) - January 2024

### Features:
- Add API library merging of additional application features and extensions
- Add API library support of checking the support of profiles with multiple variants
- Add API library support of creating VkDevice and VkInstance with multiple variants
- Add `vpGetProfileAPIVersion` profile API library
- Add `vpHasMultipleVariantsProfile` profile API library
- Add `vpGetProfileRequiredProfiles` profile API library and support of profiles with required profiles
- Add `VP_LUNARG_desktop_baseline_2024` profile
- Add `VP_LUNARG_minimum_requirements_1_3`, `VP_LUNARG_minimum_requirements_1_2`, `VP_LUNARG_minimum_requirements_1_1` and `VP_LUNARG_minimum_requirements_1_0` profiles
- Add `VP_ANDROID_15_minimums` profile
- Add `VP_HEADER_VERSION_COMPLETE` to identify the API library version

### Deprecation:
- Refactor API library to support profiles with multiple variants
- Remove API library overriding features and extensions modes
- Remove `VP_LUNARG_desktop_portability_2022` profile

## [Vulkan Profiles Tools 1.3.261](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.261.0) - August 2023

### Bugfixes:
- Fix query of capabilities of aliased extensions
- Fix error message typo
- Fix library generation when using profiles with multiple variants #464

## [Vulkan Profiles Tools 1.3.250](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.250.0) - June 2023

### Features:
- Add a setting to control how layer features are initialized when a feature is not specified in a selected profile.
- Add Profiles layer loading of profiles with multiple variants. All variants are emulated.

### Improvements:
- Indicate the corresponding device name to log message when a profile capability is not supported by the given device.

### Bugfixes:
- Fix invalid message when trying to override a supported capability to unsupported #393

## [Vulkan Profiles Tools 1.3.243](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.243.0) - April 2023

### Features:
- Add LunarG Desktop Baseline 2023 profile (Vulkan 1.2)
- Update LunarG Desktop Baseline 2022 profile (Vulkan 1.1) to match updated MoltenVK support.

## [Vulkan Profiles Tools 1.3.239](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.239.0) - February 2023

### Features:
- Add Android Baseline 2022 profile

### Improvements:
- Improve handling of `VkFormatProperties*` from profile data which can be query with any Vulkan functions

## [Vulkan Profiles Tools 1.3.236](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.236.0) - December 2022

### Features:
- Add merge script support of `VkFormatProperties3` #304 #237

### Improvements:
- Switch `BETA` to `STABLE` development status.

### Bugfixes:
- Fix warning when emulating `VK_EXT_portability_subset`

## [Vulkan Profiles Tools 1.3.231](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.231.0) - October 2022

### Features:
- Add layer settings to override portability subset. #295
- Add OR of capabilities to profile schema, version 0.8.1 #274
- Add optional capabilities to profile schema, version 0.8.1 #274

### Improvements:
- Improve message reports for unsupported capabilities by the device.
- Improve message reports for unmodifiable Vulkan capabilities.

### Bugfixes:
- Fix handling of 64 bits properties by the merge tool. #294
- Fix float build warnings. #291

## [Vulkan Profiles Tools 1.3.224](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.224.0) - August 2022

### Features:
- Add script to merge (union and intersection) multiple profiles
- Add support of the new `vk.xml` limittypes
- Add the generated `VP_LUNARG_desktop_baseline_2022` profile
- Add the generated `VP_LUNARG_desktop_portability_2022` profile

### Improvements:
- Add handling of many Vulkan capabilities
- Improve unit tests

### Bugfixes:
- Fix the impossibility to override extensions with no extension
- Fix Roadmap 2022 profile file that incorrecly required `vulkanMemoryModelAvailabilityVisibilityChains`

### Deprecation:
- Remove `VP_LUNARG_desktop_portability_2021` profile
- Remove `VP_LUNARG_desktop_portability_2021_subset` profile

## [Vulkan Profiles Tools 1.3.216](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.216.0) - June 2022

### Features:
- Add `VK_KHR_portability_enumeration` support

### Bugfixes:
- Fix Roadmap 2022 JSON file definision

## [Vulkan Profiles Tools 1.3.211](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.211.0) - April 2022

### Improvements:
- Add *Profiles layer* is generated with Python code

## [Vulkan Profiles Tools 1.3.204](https://github.com/KhronosGroup/Vulkan-Profiles/tree/sdk-1.3.204.1) - February 2022

### Features:
- Add *Vulkan Profiles schema*
  - Add `VP_KHR_roadmap_2022.json` profiles file
  - Add `VP_LUNARG_desktop_portability_2021.json` profiles file
  - Add `VP_ANDROID_baseline_2021.json` profiles file
  - Add *Vulkan Profiles schema* generator using `vk.xml`
- Add *Profiles API library* to use profile in a Vulkan application code
  - Add API to check profile support by Vulkan devices
  - Add API to create `VkDevice` using a profile
  - Add APIs for profile reflection
  - Add *Profiles API library* generator using `vk.xml`
- Add *Profiles layer* to simulate profiles during application development
  - Add support of Vulkan 1.3 and all extensions
  - Add support of the *Vulkan Profiles JSON Schema*
- Add *Profiles Comparison Table*

