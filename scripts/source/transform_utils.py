#!/usr/bin/python3
#
# Copyright (c) 2026-2026 Google, Inc.
# Copyright (C) 2026-2026 Valve Corporation
# Copyright (c) 2026-2026 LunarG, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License")
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Authors: 
# - Christophe Riccio <christophe@lunarg.com>

from enum import Enum, IntEnum
from typing import Any

from source.vulkan_object_version import (
    is_bundle_structure, 
    get_active_feature_bundles,
    get_active_property_bundles,
    get_feature_bundle_structures,
    get_property_bundle_structures,
    get_bundle_structure_core_version
)
from source.vulkan_object_utils import (
    VulkanObject, 
    VK_VERSION,
    INCONSISTENTLY_REPORTED_CORE_FLAGS,
    gatherCapabilityAliases,
    getStructByName,
    getStructCoreVersion,
    is_extension_struct_name,
    is_struct_covered_by_bundle,
    is_property_struct_covered_by_bundle,
    StructCapabilityAlias
)
from source.profiles_json_utils import (
    deep_merge_dict,
    get_block_depends,
    is_flags_value,
    is_property_satisfied,
    merge_capability_value
)


class PullBits(str, Enum):
    REQUIRED_CAPABILITIES = 'requirements'                      # Evaluates extension dependencies and pulls satisfied core/extension feature and property requirements into capability blocks.
    PROMOTED_EXTENSIONS = 'promoted'                            # Requires all extensions promoted to core up to the profile's target Vulkan version.
    ALIASES = 'aliases'                                         # Resolves and populates all equivalent capability aliases across core structures and extensions.
    IGNORE_EXTENSION_VERSIONS = 'ignore-extension-versions'     # Sets all required extension versions to 1, overriding specific extension spec versions.
    IGNORE_UNSUPPORTED = 'ignore-unsupported'                   # Skips pulling default values for feature-dependent properties when feature is unsupported.
    IGNORE_DEFAULTS = 'ignore-defaults'                         # Skips populating the members the pulled structures don't set with their default values, keeping all the Vulkan core requirements.
    IGNORE_SUBCORE = 'ignore-subcore'                           # Allows 'requirements' pulling to override profile capability values that are below Vulkan core spec requirements.
    IGNORE_UNRATIFIED = 'ignore-unratified'                     # Skips pulling unratified extensions and capability aliases during pull operations.
    DEPENDS = 'depends'                                         # With 'requirements', extracts the capabilities whose core requirement depends on a capability the profile doesn't require into capability blocks with a 'depends' condition.


class StripBits(str, Enum):
    HELPER_VALUES = 'helper-values'                # Removes non-bitpos bitmask helper values (composites, all-flags, and zero/none constants) from capability blocks.
    DUPLICATION = 'duplication'                    # Removes redundant duplicate features, properties, and extension requirements across inheritance trees and within blocks.
    PROMOTED_EXTENSIONS = 'promoted-extensions'    # Removes extensions that are already promoted to the profile's target core Vulkan version.
    UNRATIFIED = 'unratified'                      # Removes extensions and extension structures that are not ratified for Vulkan.
    DEPENDS = 'depends'                            # Strips the capabilities whose condition the profile doesn't satisfy, including the capability blocks with a 'depends' condition.
    FALSE_FEATURES = 'false-features'              # Removes the features set to false, which the profile doesn't require, e.g. for the Vulkan Profiles API library which would reject the devices supporting them.


class AnalyseBits(str, Enum):
    API_VERSION = 'api-version'                    # Checks that inherited required profiles do not target newer Vulkan API versions.
    EXTENSIONS = 'extensions'                      # Checks that core structures match profile API version and extension structures belong to declared extensions.
    ALIASES = 'aliases'                            # Checks member value consistency across aliased capability structures.
    UNRATIFIED = 'unratified'                      # Checks that all enabled extensions in the profile are ratified for Vulkan.
    SUBCORE_CAPABILITIES = 'subcore'               # Checks for profile capability values (features/properties) below Vulkan core specification baselines.
    DEPENDS = 'depends'                            # Checks that the capability blocks with a 'depends' condition don't require instance extensions, and that the unconditional properties don't contradict the value of the devices not supporting a capability the profile doesn't require.


class WorkaroundBits(str, Enum):
    DRIVER_ID = 'driver-id'                        # Sets the driverID of the device reports from their driverName, when the device report exporter didn't know the driver ID (e.g. a null or '_KHR' driverID for KosmicKrisp).
    STRINGS_64_BIT = '64-bit-strings'              # Converts to numbers the 64-bit integer values (VkDeviceSize, uint64_t, int64_t, ...) the device report exporter wrote as strings (e.g. "4096").
    FLAGS_AS_NUMBERS = 'flags-as-numbers'          # Converts to lists of flag bit names the flags values the device report exporter wrote as numbers or numeric strings (e.g. "0" for an empty list).
    ENUMS_AS_NUMBERS = 'enums-as-numbers'          # Converts to enum value names the enum values the device report exporter wrote as numbers or numeric strings (e.g. 1000117000 for an extension image layout).
    NULL_ARRAYS = 'null-arrays'                    # Converts to empty arrays the pointer array members the device report exporter wrote as "NULL" (e.g. the pLayeredApis of a layeredApiCount of 0 written by vulkaninfo).
    UNKNOWN_EXTENSIONS = 'unknown-extensions'      # Removes the extensions, structures and formats unknown to the Vulkan registry (e.g. the private VK_NV_internal_nvpresent written by vulkaninfo, or the structures of the disabled VK_KHR_portability_subset).
    UNSUPPORTED_FEATURE_PROPERTIES = 'unsupported-feature-properties'  # Sets the properties of a feature the device doesn't support to the Vulkan core value of the devices not supporting it, when there is one (e.g. 0 for maxGeometryShaderInvocations without geometryShader).
    MISMATCHING_ALIASES_EXTRA = 'mismatching-aliases-extra'  # Sets the aliased VkBool32 property members with an 'exact' limittype and mismatching values to false (e.g. uniformTexelBufferOffsetSingleTexelAlignment false in VkPhysicalDeviceVulkan13Properties and true in VkPhysicalDeviceTexelBufferAlignmentPropertiesEXT).
    MISMATCHING_ALIASES = 'mismatching-aliases'      # Sets the aliased property members with mismatching values to their least capable value following their limittype (e.g. false for an integerDotProduct*Accelerated member true in VkPhysicalDeviceShaderIntegerDotProductPropertiesKHR and false in VkPhysicalDeviceVulkan13Properties).
    UNDECLARED_EXTENSION_STRUCTURES = 'undeclared-extension-structures'  # Removes the extension structures whose extension the capability block doesn't declare (e.g. VkPhysicalDeviceMaintenance7PropertiesKHR without VK_KHR_maintenance7).


class CategoryPriority(IntEnum):
    """Defines structure category sorting precedence during capability block sorting (lower value = higher priority)."""
    CORE = 0    # Standard Vulkan core structures (version bundle and split core).
    KHR = 1     # Khronos-ratified extension structures (*KHR).
    EXT = 2     # Multivendor extension structures (*EXT).
    VENDOR = 3  # Single-vendor extension structures (*NV, *AMD, *QCOM, *ARM, etc.).


class CoreStructTier(IntEnum):
    """Categorizes core structures by structural group type when sorting capability blocks."""
    BUNDLE = 0  # Aggregated versioned bundle structures (e.g., 'VkPhysicalDeviceFeatures', 'VkPhysicalDeviceVulkan12Features').
    SPLIT = 1   # Fine-grained split core structures (e.g., 'VkPhysicalDeviceMultiviewFeatures').


class ExtensionPriority(IntEnum):
    """Priority order for tie-breaking independent extensions when sorting extension lists."""
    KHR = 0     # Khronos-ratified extensions (VK_KHR_*).
    EXT = 1     # Multivendor extensions (VK_EXT_*).
    VENDOR = 2  # Single-vendor extensions (VK_VENDOR_*).


class MemberSortFallback(IntEnum):
    """Fallback index position for structure members not found in C struct definitions."""
    UNKNOWN_MEMBER_INDEX = 9999  # Members missing from the vk.xml struct definition are sorted to the end of the dictionary.


def _restore_member_orders(target_dict: dict[str, dict], original_orders: dict[str, list[str]]):
    """Restores pre-existing member key insertion sequence for non-bundle structures."""
    for struct_name, members in target_dict.items():
        if isinstance(members, dict) and struct_name in original_orders:
            orig_order = original_orders[struct_name]
            reordered = {}
            for m_name in orig_order:
                if m_name in members:
                    reordered[m_name] = members[m_name]
            for m_name, val in members.items():
                if m_name not in reordered:
                    reordered[m_name] = val
            target_dict[struct_name] = reordered


def canonicalize_capabilities_for_version(
    vk: VulkanObject, 
    api_version: VK_VERSION, 
    features_dict: dict[str, dict[str, bool]], 
    properties_dict: dict[str, Any]
) -> tuple[dict[str, dict[str, bool]], dict[str, Any]]:
    """
    Remaps split structure capabilities into active bundle structures for api_version
    and removes redundant split structures covered by active bundle structures.
    Preserves original member key insertion order from input JSON files.
    Ensures version bundle structures are ordered strictly by Vulkan version.
    """
    new_features: dict[str, dict[str, bool]] = {}
    new_properties: dict[str, Any] = {}

    active_feature_bundles = get_active_feature_bundles(api_version)
    active_property_bundles = get_active_property_bundles(api_version)

    orig_feature_orders = {s: list(m.keys()) for s, m in features_dict.items() if isinstance(m, dict)}
    orig_property_orders = {s: list(p.keys()) for s, p in properties_dict.items() if isinstance(p, dict)}

    # 1. Features remapping and deduplication
    sorted_feature_structs = sorted(
        features_dict.keys(),
        key=lambda s: (0 if is_bundle_structure(s) else 1)
    )

    for struct_name in sorted_feature_structs:
        members = features_dict[struct_name]
        if not isinstance(members, dict):
            continue

        is_covered = False
        if active_feature_bundles and not is_bundle_structure(struct_name):
            for bundle in active_feature_bundles:
                bundle_intro_ver = get_bundle_structure_core_version(bundle)
                if bundle_intro_ver != VK_VERSION.NONE and api_version < bundle_intro_ver:
                    continue

                if is_struct_covered_by_bundle(vk, bundle, struct_name):
                    is_covered = True
                    for member_name, val in members.items():
                        if val:
                            target_member = member_name
                            bundle_obj = vk.structs.get(bundle) or getStructByName(vk.structs, bundle)
                            bundle_member_names = {m.name for m in getattr(bundle_obj, 'members', [])} if bundle_obj else set()
                            
                            if member_name not in bundle_member_names:
                                aliases = gatherCapabilityAliases(vk, StructCapabilityAlias(struct_name, member_name))
                                for alias in aliases:
                                    if isinstance(alias, StructCapabilityAlias) and alias.struct == bundle:
                                        target_member = alias.member
                                        break
                            
                            new_features.setdefault(bundle, {})[target_member] = True
                    break

        if not is_covered:
            for member_name, val in members.items():
                new_features.setdefault(struct_name, {})[member_name] = val

    # Order bundle feature structures strictly by Vulkan version (1.0 -> max version)
    ordered_new_features = {}
    feature_bundle_order = ["VkPhysicalDeviceFeatures"] + get_feature_bundle_structures(api_version, vk)
    for b_name in feature_bundle_order:
        if b_name in new_features:
            ordered_new_features[b_name] = new_features[b_name]
    for s_name, members in new_features.items():
        if s_name not in ordered_new_features:
            ordered_new_features[s_name] = members
    new_features = ordered_new_features

    _restore_member_orders(new_features, orig_feature_orders)

    # 2. Properties remapping and deduplication
    sorted_property_structs = sorted(
        properties_dict.keys(),
        key=lambda s: (0 if is_bundle_structure(s) else 1)
    )

    for struct_name in sorted_property_structs:
        prop_data = properties_dict[struct_name]
        if not isinstance(prop_data, dict):
            continue

        is_covered = False
        if active_property_bundles and not is_bundle_structure(struct_name):
            for bundle in active_property_bundles:
                bundle_intro_ver = get_bundle_structure_core_version(bundle)
                if bundle_intro_ver != VK_VERSION.NONE and api_version < bundle_intro_ver:
                    continue

                if is_property_struct_covered_by_bundle(vk, bundle, struct_name):
                    is_covered = True
                    bundle_obj = vk.structs.get(bundle) or getStructByName(vk.structs, bundle)
                    bundle_member_names = {m.name for m in getattr(bundle_obj, 'members', [])} if bundle_obj else set()

                    for prop_name, prop_val in prop_data.items():
                        target_prop_name = prop_name
                        if prop_name not in bundle_member_names:
                            aliases = gatherCapabilityAliases(vk, StructCapabilityAlias(struct_name, prop_name))
                            for alias in aliases:
                                if isinstance(alias, StructCapabilityAlias) and alias.struct == bundle:
                                    target_prop_name = alias.member
                                    break
                        
                        bundle_props = new_properties.setdefault(bundle, {})
                        if target_prop_name in bundle_props:
                            bundle_props[target_prop_name] = merge_capability_value(target_prop_name, bundle_props[target_prop_name], prop_val)
                        else:
                            bundle_props[target_prop_name] = prop_val
                    break

        if not is_covered:
            new_properties[struct_name] = prop_data

    # Order bundle property structures strictly by Vulkan version (1.0 -> max version)
    ordered_new_properties = {}
    property_bundle_order = ["VkPhysicalDeviceProperties"] + get_property_bundle_structures(api_version, vk)
    for b_name in property_bundle_order:
        if b_name in new_properties:
            ordered_new_properties[b_name] = new_properties[b_name]
    for s_name, prop_data in new_properties.items():
        if s_name not in ordered_new_properties:
            ordered_new_properties[s_name] = prop_data
    new_properties = ordered_new_properties

    _restore_member_orders(new_properties, orig_property_orders)

    return new_features, new_properties


def get_parent_property_value(parent_props_dict: dict, struct_name: str, prop_name: str, vk: VulkanObject) -> tuple[bool, Any]:
    """
    Looks up parent_props_dict for struct_name::prop_name or any of its capability aliases.
    Returns (True, parent_val) if found, or (False, None) if not found in parent.
    """
    query_id = StructCapabilityAlias(struct_name, prop_name)
    aliases = [query_id] + gatherCapabilityAliases(vk, query_id)

    for alias in aliases:
        if not isinstance(alias, StructCapabilityAlias):
            continue
        a_struct = alias.struct
        a_member = alias.member

        if isinstance(parent_props_dict, dict) and a_struct in parent_props_dict:
            s_data = parent_props_dict[a_struct]
            if isinstance(s_data, dict):
                if a_struct == "VkPhysicalDeviceProperties":
                    if "limits" in s_data and isinstance(s_data["limits"], dict) and a_member in s_data["limits"]:
                        return (True, s_data["limits"][a_member])
                    if "sparseProperties" in s_data and isinstance(s_data["sparseProperties"], dict) and a_member in s_data["sparseProperties"]:
                        return (True, s_data["sparseProperties"][a_member])
                else:
                    if a_member in s_data:
                        return (True, s_data[a_member])

    return (False, None)


def get_parent_feature_value(parent_features: dict | set, struct_name: str, feat_name: str, vk: VulkanObject) -> tuple[bool, bool]:
    """
    Looks up parent_features for struct_name::feat_name or any of its capability aliases.
    Returns (True, parent_val) if found, or (False, False) if not found in parent context.
    """
    query_id = StructCapabilityAlias(struct_name, feat_name)
    aliases = [query_id] + gatherCapabilityAliases(vk, query_id)

    is_set = isinstance(parent_features, set)

    for alias in aliases:
        if not isinstance(alias, StructCapabilityAlias):
            continue
        a_struct = alias.struct
        a_member = alias.member

        if is_set:
            if (a_struct, a_member) in parent_features:
                return (True, True)
        elif isinstance(parent_features, dict):
            if a_struct in parent_features:
                s_data = parent_features[a_struct]
                if isinstance(s_data, dict) and a_member in s_data:
                    return (True, bool(s_data[a_member]))

    return (False, False)


def isStructExtensionEnabled(vk: VulkanObject, struct_name: str, version: VK_VERSION, enabled_exts: set[str]) -> bool:
    req_exts = set()

    if hasattr(vk, 'aliasTypeRequirements') and struct_name in vk.aliasTypeRequirements:
        req_exts.update(vk.aliasTypeRequirements[struct_name].keys())

    struct_obj = vk.structs.get(struct_name)
    if struct_obj:
        if hasattr(struct_obj, 'definingRequirements') and struct_obj.definingRequirements:
            req_exts.update(struct_obj.definingRequirements.keys())
        elif hasattr(struct_obj, 'extensions') and struct_obj.extensions:
            req_exts.update(struct_obj.extensions)

    is_ext_struct = is_extension_struct_name(vk, struct_name) or (
        struct_obj and hasattr(struct_obj, 'name') and is_extension_struct_name(vk, struct_obj.name)
    )

    if is_ext_struct:
        if not req_exts:
            return False
        for req in req_exts:
            if req in enabled_exts:
                return True
        return False

    core_ver = getStructCoreVersion(vk, struct_name)
    if core_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and version >= core_ver:
        return True

    if not req_exts:
        return True

    for req in req_exts:
        if req in enabled_exts:
            return True

        if req.startswith("VK_VERSION_") or req.startswith("VK_API_VERSION_"):
            ver = VK_VERSION.from_string(req)
            if ver != VK_VERSION.NONE and version != VK_VERSION.NONE and version >= ver:
                return True

        ext_obj = vk.extensions.get(req)
        if ext_obj and getattr(ext_obj, 'promotedTo', None):
            promoted_ver = VK_VERSION.from_string(ext_obj.promotedTo)
            if promoted_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and version >= promoted_ver:
                return True

    return False


def filter_features_against_context(
    vk: VulkanObject,
    features_dict: dict[str, dict[str, bool]],
    context_features: dict[str, dict[str, bool]] | set[tuple[str, str]],
    ignore_subcore: bool = False
) -> dict[str, dict[str, bool]]:
    """Filters candidate feature requirements against accumulated context features."""
    filtered_features = {}
    for s_name, members in features_dict.items():
        if not isinstance(members, dict):
            continue
        new_members = {}
        for feat_name, feat_val in members.items():
            if not feat_val:
                continue

            found_in_ctx, ctx_val = get_parent_feature_value(
                context_features, s_name, feat_name, vk
            )
            if not found_in_ctx:
                new_members[feat_name] = feat_val
            elif ignore_subcore and not ctx_val:
                new_members[feat_name] = feat_val

        if new_members:
            filtered_features[s_name] = new_members
    return filtered_features


def filter_properties_against_context(
    vk: VulkanObject,
    properties_dict: dict[str, Any],
    context_properties: dict[str, Any],
    ignore_subcore: bool = False
) -> dict[str, Any]:
    """
    Filters candidate property requirements against accumulated context properties.
    A flags requirement is combined with the context value rather than overridden by it: it is kept
    unless the context value already includes all its flags, e.g. a pulled VK_SHADER_STAGE_COMPUTE_BIT
    requirement is kept when the context only requires VK_SHADER_STAGE_FRAGMENT_BIT. The flags drivers
    report inconsistently (INCONSISTENTLY_REPORTED_CORE_FLAGS) are not combined, unless ignore_subcore is set.
    """
    def get_kept_value(s_name: str, prop_name: str, ctx_val: Any, prop_val: Any) -> Any:
        """Returns the requirement kept against the context value, or None when it is not kept."""
        if ignore_subcore:
            return None if is_property_satisfied(ctx_val, prop_val, prop_name) else prop_val
        if not is_flags_value(prop_val):
            return None
        inconsistent_flags, _ = INCONSISTENTLY_REPORTED_CORE_FLAGS.get((s_name, prop_name), (frozenset(), None))
        combined_val = [flag for flag in prop_val if flag not in inconsistent_flags]
        if not combined_val or is_property_satisfied(ctx_val, combined_val, prop_name):
            return None
        return combined_val

    filtered_properties = {}
    for s_name, p_data in properties_dict.items():
        if not isinstance(p_data, dict):
            continue

        if s_name == "VkPhysicalDeviceProperties":
            new_s_data = {}
            for sub_group_name, sub_dict in p_data.items():
                if not isinstance(sub_dict, dict):
                    continue
                new_sub_dict = {}
                for prop_name, prop_val in sub_dict.items():
                    found_in_ctx, ctx_val = get_parent_property_value(
                        context_properties, s_name, prop_name, vk
                    )
                    if not found_in_ctx:
                        new_sub_dict[prop_name] = prop_val
                    else:
                        kept_val = get_kept_value(s_name, prop_name, ctx_val, prop_val)
                        if kept_val is not None:
                            new_sub_dict[prop_name] = kept_val
                if new_sub_dict:
                    new_s_data[sub_group_name] = new_sub_dict
            if new_s_data:
                filtered_properties[s_name] = new_s_data
        else:
            new_p_data = {}
            for prop_name, prop_val in p_data.items():
                found_in_ctx, ctx_val = get_parent_property_value(
                    context_properties, s_name, prop_name, vk
                )
                if not found_in_ctx:
                    new_p_data[prop_name] = prop_val
                else:
                    kept_val = get_kept_value(s_name, prop_name, ctx_val, prop_val)
                    if kept_val is not None:
                        new_p_data[prop_name] = kept_val
            if new_p_data:
                filtered_properties[s_name] = new_p_data
    return filtered_properties


def get_format_flag_converter(vk: VulkanObject):
    """Returns the FormatFeatureFlagConverter of a VulkanObject, built once."""
    from source.format_flag_converter import FormatFeatureFlagConverter

    converter = getattr(vk, '_format_flag_converter', None)
    if converter is None:
        converter = FormatFeatureFlagConverter(vk)
        vk._format_flag_converter = converter
    return converter


def get_context_format_flags(vk: VulkanObject, context_formats: dict, format_name: str, member_name: str) -> list[str] | None:
    """
    Returns the VkFormatFeatureFlags of a format member defined by the context formats, None when the context
    doesn't define the member. The VkFormatProperties3 flags are converted to their VkFormatFeatureFlags equivalent.
    """
    format_structs = context_formats.get(format_name)
    if not isinstance(format_structs, dict):
        return None

    flags = None
    for struct_name, members in format_structs.items():
        if not isinstance(members, dict) or member_name not in members or not isinstance(members[member_name], list):
            continue
        struct_flags = members[member_name]
        if struct_name.startswith('VkFormatProperties3'):
            struct_flags = get_format_flag_converter(vk).to_flag32_list(struct_flags)
        elif struct_name != 'VkFormatProperties':
            continue
        flags = (flags or []) + [flag for flag in struct_flags if flag not in (flags or [])]
    return flags


def filter_formats_against_context(
    vk: VulkanObject,
    formats_dict: dict[str, Any],
    context_formats: dict[str, Any]
) -> dict[str, Any]:
    """
    Filters candidate format requirements against accumulated context formats.
    As the flags properties, a format requirement is combined with the context value rather than overridden by it:
    it is kept unless the context value already includes all its flags, whether the context defines them with
    VkFormatProperties or VkFormatProperties3. When a member of a format structure is kept, all the members of
    the structure are kept, so the pulled format requirements are complete, e.g. for 'aliases' to derive the
    VkFormatProperties3 requirements.
    """
    filtered_formats = {}
    for format_name, structs in formats_dict.items():
        if not isinstance(structs, dict):
            continue
        new_structs = {}
        for struct_name, members in structs.items():
            if not isinstance(members, dict):
                continue
            for member_name, flags in members.items():
                ctx_flags = get_context_format_flags(vk, context_formats, format_name, member_name)
                if ctx_flags is None or not all(flag in ctx_flags for flag in flags):
                    new_structs[struct_name] = members
                    break
        if new_structs:
            filtered_formats[format_name] = new_structs
    return filtered_formats


def update_context_from_capabilities(
    caps_dict: dict,
    context_features: dict[str, dict[str, bool]] | set[tuple[str, str]],
    context_properties: dict[str, Any],
    context_extensions: set[str],
    context_formats: dict[str, Any] | None = None
):
    """
    Updates accumulated capabilities context with entries from caps_dict.
    A capability block with a 'depends' condition doesn't update the context: its requirements
    only apply to the devices satisfying the condition.
    """
    if get_block_depends(caps_dict) is not None:
        return

    if "extensions" in caps_dict and isinstance(caps_dict["extensions"], dict):
        context_extensions.update(caps_dict["extensions"].keys())

    if "features" in caps_dict and isinstance(caps_dict["features"], dict):
        if isinstance(context_features, dict):
            deep_merge_dict(context_features, caps_dict["features"])
        elif isinstance(context_features, set):
            for s_name, members in caps_dict["features"].items():
                if isinstance(members, dict):
                    for m_name, val in members.items():
                        if val:
                            context_features.add((s_name, m_name))

    if "properties" in caps_dict and isinstance(caps_dict["properties"], dict):
        deep_merge_dict(context_properties, caps_dict["properties"])

    if context_formats is not None and "formats" in caps_dict and isinstance(caps_dict["formats"], dict):
        deep_merge_dict(context_formats, caps_dict["formats"])