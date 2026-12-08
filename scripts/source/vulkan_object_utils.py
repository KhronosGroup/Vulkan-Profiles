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

import functools
import importlib.resources
import logging
import tempfile
import os
import re
import sys
from xml.etree import ElementTree
from typing import Any
from dataclasses import dataclass
from enum import Enum

from vulkan_object import (
    VulkanObject, CapabilityAlias, StructCapabilityAlias, ExtensionCapabilityAlias,
    Version, FeatureRequirement
)

from reg import Registry
from base_generator import BaseGenerator, BaseGeneratorOptions, SetOutputDirectory, SetOutputFileName, SetTargetApiName, SetMergedApiNames
from source.vulkan_object_version import VK_VERSION, get_bundle_structure_core_version, is_bundle_structure
from source.vulkan_object_expression_parsing import collectExtensions, evalExpression
try:
    from source.vulkan_object_data import (
        DEFAULT_CORE_FORMAT_REQUIREMENTS,
        DEFAULT_CORE_PROPERTY_REQUIREMENTS,
        DEFAULT_EXTENSION_FORMAT_REQUIREMENTS,
        DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS,
        INCONSISTENTLY_REPORTED_CORE_FLAGS,
        FormatRequirement,
        PropertyRequirement,
        VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS
    )
except ImportError:
    from vulkan_object_data import (
        DEFAULT_CORE_FORMAT_REQUIREMENTS,
        DEFAULT_CORE_PROPERTY_REQUIREMENTS,
        DEFAULT_EXTENSION_FORMAT_REQUIREMENTS,
        DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS,
        INCONSISTENTLY_REPORTED_CORE_FLAGS,
        FormatRequirement,
        PropertyRequirement,
        VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS
    )

__all__ = [
    'getVulkanObject',
    'VulkanObject',
    'get_member_unsupported_default'
]

_strict_property_requirements = False


def setStrictPropertyRequirements(enabled: bool) -> None:
    """When enabled, initVulkanObject exits with an error if property structure members have no default property requirement."""
    global _strict_property_requirements
    _strict_property_requirements = enabled


def _bakeDefaultVersionsIfMissing(vk: VulkanObject):
    if 'VK_VERSION_1_0' not in vk.versions:
        try:
            v10_obj = Version(
                name='VK_VERSION_1_0',
                nameString='"VK_VERSION_1_0"',
                nameApi='VK_API_VERSION_1_0',
                featureRequirement=[
                    FeatureRequirement('VkPhysicalDeviceFeatures', 'robustBufferAccess', '!VK_KHR_portability_subset')
                ],
                propertyRequirement=[]
            )
        except TypeError:
            v10_obj = Version(
                name='VK_VERSION_1_0',
                nameString='"VK_VERSION_1_0"',
                nameApi='VK_API_VERSION_1_0',
                featureRequirement=[
                    FeatureRequirement('VkPhysicalDeviceFeatures', 'robustBufferAccess', '!VK_KHR_portability_subset')
                ]
            )
            v10_obj.propertyRequirement = []
        vk.versions['VK_VERSION_1_0'] = v10_obj
    else:
        v10_obj = vk.versions['VK_VERSION_1_0']
        if not getattr(v10_obj, 'featureRequirement', None):
            v10_obj.featureRequirement = [
                FeatureRequirement('VkPhysicalDeviceFeatures', 'robustBufferAccess', '!VK_KHR_portability_subset')
            ]


def _bakeDefaultPropertiesIfMissing(vk: VulkanObject):
    """Ensures core and extension default property requirements are baked into vk objects."""
    # 1. Bake Core Version Property Requirements
    for ver_name, default_props in DEFAULT_CORE_PROPERTY_REQUIREMENTS.items():
        ver_obj = vk.versions.get(ver_name)
        if ver_obj is None:
            try:
                ver_obj = Version(
                    name=ver_name,
                    nameString=f'"{ver_name}"',
                    nameApi=ver_name.replace('VK_', 'VK_API_'),
                    featureRequirement=[],
                    propertyRequirement=[]
                )
            except TypeError:
                ver_obj = Version(
                    name=ver_name,
                    nameString=f'"{ver_name}"',
                    nameApi=ver_name.replace('VK_', 'VK_API_'),
                    featureRequirement=[]
                )
                ver_obj.propertyRequirement = []
            vk.versions[ver_name] = ver_obj
        else:
            if not hasattr(ver_obj, 'propertyRequirement') or ver_obj.propertyRequirement is None:
                ver_obj.propertyRequirement = []

        existing_req_names = {
            (req.struct, req.name) for req in ver_obj.propertyRequirement
        }
        for dp in default_props:
            if (dp.struct, dp.name) not in existing_req_names:
                ver_obj.propertyRequirement.append(dp)

    # 2. Bake Extension Property Requirements
    if hasattr(vk, 'extensions'):
        for ext_name, default_props in DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS.items():
            ext_obj = vk.extensions.get(ext_name)
            if ext_obj is not None:
                if not hasattr(ext_obj, 'propertyRequirement') or ext_obj.propertyRequirement is None:
                    ext_obj.propertyRequirement = []
                existing_req_names = {
                    (req.struct, req.name) for req in ext_obj.propertyRequirement
                }
                for dp in default_props:
                    if (dp.struct, dp.name) not in existing_req_names:
                        ext_obj.propertyRequirement.append(dp)


def _bakeDefaultFormatsIfMissing(vk: VulkanObject):
    """Bakes the core and extension format requirements into the formatRequirement of the vk versions and extensions."""
    for ver_name, default_formats in DEFAULT_CORE_FORMAT_REQUIREMENTS.items():
        ver_obj = vk.versions.get(ver_name)
        if ver_obj is None:
            continue
        if getattr(ver_obj, 'formatRequirement', None) is None:
            ver_obj.formatRequirement = []
        existing_req_names = { (req.format, req.struct, req.name) for req in ver_obj.formatRequirement }
        for req in default_formats:
            if (req.format, req.struct, req.name) not in existing_req_names:
                ver_obj.formatRequirement.append(req)

    for ext_obj in vk.extensions.values():
        if getattr(ext_obj, 'formatRequirement', None) is None:
            ext_obj.formatRequirement = []
    for ext_name, default_formats in DEFAULT_EXTENSION_FORMAT_REQUIREMENTS.items():
        ext_obj = vk.extensions.get(ext_name)
        if ext_obj is None:
            continue
        existing_req_names = { (req.format, req.struct, req.name) for req in ext_obj.formatRequirement }
        for req in default_formats:
            if (req.format, req.struct, req.name) not in existing_req_names:
                ext_obj.formatRequirement.append(req)

    for ver_obj in vk.versions.values():
        if getattr(ver_obj, 'formatRequirement', None) is None:
            ver_obj.formatRequirement = []


def _checkMissingPropertyRequirements(vk: VulkanObject) -> list[str]:
    """Logs and returns every property structure member that has no PropertyRequirement in vk.

    Property structures are VkPhysicalDeviceProperties and the structures extending VkPhysicalDeviceProperties2.
    A requirement with a None value (implementation-dependent) counts as listed. Members missing a requirement
    typically come from a new vk.xml and need to be added to DEFAULT_CORE_PROPERTY_REQUIREMENTS or
    DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS.
    """
    listed_members = set()
    for owner in list(vk.versions.values()) + list(vk.extensions.values()):
        for req in getattr(owner, 'propertyRequirement', None) or []:
            struct_obj = getStructByName(vk.structs, req.struct)
            listed_members.add((struct_obj.name if struct_obj else req.struct, req.name))
    listed_structs = {struct_name for struct_name, _ in listed_members}

    missing_members = []

    def checkStruct(struct_name: str):
        for member in vk.structs[struct_name].members:
            if member.name in ('sType', 'pNext'):
                continue
            # Nested structures with their own requirements (VkPhysicalDeviceLimits, VkPhysicalDeviceSparseProperties)
            if member.type in listed_structs and not member.pointer:
                checkStruct(member.type)
            elif (struct_name, member.name) not in listed_members:
                missing_members.append(f'{struct_name}::{member.name}')

    property_structs = ['VkPhysicalDeviceProperties'] + sorted(
        struct_name for struct_name, struct_obj in vk.structs.items()
        if 'VkPhysicalDeviceProperties2' in struct_obj.extends
    )
    for struct_name in property_structs:
        if struct_name in vk.structs:
            checkStruct(struct_name)

    if missing_members:
        logging.error(
            f'{len(missing_members)} property structure members have no default property requirement, '
            'add them to DEFAULT_CORE_PROPERTY_REQUIREMENTS or DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS:\n'
            + '\n'.join(f'    {name}' for name in missing_members)
        )
        if _strict_property_requirements:
            sys.exit(1)

    return missing_members


def _applyPropertyLimitTypeWorkarounds(xml_root: ElementTree.Element | None = None, vk: VulkanObject | None = None) -> None:
    """Applies overrides for incorrect limittypes in vk.xml and the generated VulkanObject."""
    if xml_root is not None:
        for type_elem in xml_root.findall(".//type[@category='struct']"):
            struct_name = type_elem.get("name")
            if struct_name in VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS:
                overrides = VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS[struct_name]
                for member in type_elem.findall("member"):
                    name_elem = member.find("name")
                    if name_elem is not None and name_elem.text in overrides:
                        member.set("limittype", overrides[name_elem.text])

    if vk is not None and hasattr(vk, 'structs'):
        for struct_name, overrides in VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS.items():
            struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
            if struct_obj and hasattr(struct_obj, 'members'):
                for member in struct_obj.members:
                    if member.name in overrides:
                        member.limitType = overrides[member.name]


@functools.lru_cache(maxsize=1)
def initVulkanObject(target_api: str = 'vulkan', alternative_xml: str = None, video: bool = False) -> VulkanObject:
    class _InternalGenerator(BaseGenerator):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)

        def generate(self):
            pass

    with tempfile.TemporaryDirectory() as output_dir:
        SetOutputDirectory(output_dir)
        SetOutputFileName("unused.txt")
        SetTargetApiName(target_api)
        SetMergedApiNames(None)

        xml_path = None

        if alternative_xml:
            if not os.path.isfile(alternative_xml):
                raise FileNotFoundError(f"The provided alternative XML file does not exist or is not a file: {alternative_xml}")
            xml_path = alternative_xml
        else:
            try:
                resource_path = importlib.resources.files('vulkan_object').joinpath('vk.xml')
                if resource_path.is_file():
                    xml_path = str(resource_path)
            except (ImportError, ModuleNotFoundError, TypeError):
                xml_path = None

            if xml_path is None:
                base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                fallback_path = os.path.join(base_dir, 'vulkan_object', 'vk.xml')
                if os.path.exists(fallback_path):
                    xml_path = fallback_path

            if xml_path is None:
                raise RuntimeError("Could not find the bundled vk.xml - something has gone wrong with packaging.")

        video_xml_path = None
        if video:
            video_xml_path = xml_path[:-6] + 'video.xml'

        generator = _InternalGenerator()
        base_options = BaseGeneratorOptions(videoXmlPath=video_xml_path)
        reg = Registry(generator, base_options)
        tree = ElementTree.parse(xml_path)
        
        # Apply limittype workarounds on loaded XML AST
        _applyPropertyLimitTypeWorkarounds(xml_root=tree.getroot())
        
        reg.loadElementTree(tree)
        reg.apiGen()

        vk = generator.vk
        
        # Ensure VulkanObject member instances reflect the overrides
        _applyPropertyLimitTypeWorkarounds(vk=vk)
        
        _bakeDefaultVersionsIfMissing(vk)
        _bakeDefaultPropertiesIfMissing(vk)
        _bakeDefaultFormatsIfMissing(vk)
        _checkMissingPropertyRequirements(vk)

        return vk

def getStructByName(structs_dict, struct_name):
    if struct_name in structs_dict:
        return structs_dict[struct_name]
    return next((struct_obj for struct_obj in structs_dict.values() if struct_name in struct_obj.aliases), None)

def getMemberByName(search_struct, member_name):
    return next((member for member in search_struct.members if member.name == member_name), None)

def getExtensionPromotedTo(vk: VulkanObject, ext_name: str) -> list[str]:
    """Retrieves the list of 'promotedto' targets for an extension from vk.xml."""
    if hasattr(vk, 'extensions') and ext_name in vk.extensions:
        ext_obj = vk.extensions[ext_name]
        promoted = getattr(ext_obj, 'promotedTo', None) or getattr(ext_obj, 'promotedto', None) or getattr(ext_obj, 'promoted_to', None)
        if isinstance(promoted, list):
            return [str(p.name if hasattr(p, 'name') else p) for p in promoted if p]
        elif isinstance(promoted, str) and promoted:
            return [p.strip() for p in promoted.split(',') if p.strip()]
        elif promoted is not None and hasattr(promoted, 'name'):
            return [str(promoted.name)]
    return []


def gatherExtensionPromotionTargets(vk: VulkanObject, ext_name: str) -> list[str]:
    """Retrieves the extensions and versions ext_name was promoted to, following the promotion chain,
    e.g. VK_KHR_vertex_attribute_divisor and VK_VERSION_1_4 for VK_EXT_vertex_attribute_divisor."""
    targets: list[str] = []
    pending = getExtensionPromotedTo(vk, ext_name)
    while pending:
        target = pending.pop(0)
        if target in targets:
            continue
        targets.append(target)
        pending.extend(getExtensionPromotedTo(vk, target))
    return targets


class ExtensionAliasType(Enum):
    """How the structures and commands of a promoted extension alias those of the extensions and versions it was promoted to."""
    PURE = 'pure'        # All aliased, e.g. VK_NV_compute_shader_derivatives promoted to VK_KHR_compute_shader_derivatives
    PARTIAL = 'partial'  # Some aliased, e.g. VkPhysicalDeviceCooperativeVectorFeaturesNV isn't an alias of VkPhysicalDeviceCooperativeVectorFeaturesEXT
    NONE = 'none'        # None aliased, e.g. VK_EXT_4444_formats promoted to Vulkan 1.3 without VkPhysicalDevice4444FormatsFeaturesEXT


def _isDefinedByPromotionTargets(vk: VulkanObject, targets: list[str], extensions: list[str], version) -> bool:
    """Returns True if a structure or command, defined by extensions and version, is defined by one of the promotion targets."""
    if any(target in extensions for target in targets if target in vk.extensions):
        return True
    if version is None:
        return False
    defined_version = VK_VERSION.from_string(version.name)
    for target in targets:
        if target in vk.extensions:
            continue
        target_version = VK_VERSION.from_string(target)
        if target_version != VK_VERSION.NONE and defined_version <= target_version:
            return True
    return False


def getExtensionAliasType(vk: VulkanObject, ext_name: str) -> ExtensionAliasType | None:
    """Returns how the structures and commands of ext_name alias those of the extensions and versions it was promoted to,
    None when ext_name isn't a promoted extension.

    A structure or command is aliased when vk.xml declares it as an alias of one defined by a promotion target, which also aliases
    the structure type identifiers. A promoted extension without structure nor command, e.g. VK_KHR_spirv_1_4, is PURE.
    Structures and commands from the extension interactions that weren't promoted, e.g. VkDeviceGroupPresentCapabilitiesKHR of
    VK_KHR_device_group, aren't aliased.
    """
    if ext_name not in vk.extensions:
        return None
    targets = gatherExtensionPromotionTargets(vk, ext_name)
    if not targets:
        return None

    extension = vk.extensions[ext_name]
    # The extension structures are the structures that aren't aliases: the promotion target structure for an aliased one
    aliased = [_isDefinedByPromotionTargets(vk, targets, struct.extensions, struct.version) for struct in extension.structs]
    for command in extension.commands:
        aliased_command = vk.commands.get(command.alias) if command.alias is not None else None
        aliased.append(aliased_command is not None and _isDefinedByPromotionTargets(vk, targets, aliased_command.extensions, aliased_command.version))

    if all(aliased):
        return ExtensionAliasType.PURE
    if any(aliased):
        return ExtensionAliasType.PARTIAL
    return ExtensionAliasType.NONE


def gatherStructsPromotedDifferently(vk: VulkanObject, ext_name: str) -> dict[str, str]:
    """Gathers the structures of a PARTIAL or NONE promoted extension that a promotion target redefines instead of aliasing them.

    Returns the promotion target structure by structure of ext_name, both the names that aren't aliases, e.g.
    VkPhysicalDeviceCooperativeVectorFeaturesEXT for VkPhysicalDeviceCooperativeVectorFeaturesNV. The promotion target structure
    is the one with the same name without vendor tag, its aliases included. The structures of ext_name that the promotion targets
    don't redefine, e.g. VkPhysicalDevice4444FormatsFeaturesEXT, aren't gathered.
    """
    if getExtensionAliasType(vk, ext_name) not in (ExtensionAliasType.PARTIAL, ExtensionAliasType.NONE):
        return {}
    targets = gatherExtensionPromotionTargets(vk, ext_name)

    # The promotion target structures by their names without vendor tag, aliases included
    target_structs: dict[str, str] = {}
    for struct in vk.structs.values():
        if _isDefinedByPromotionTargets(vk, targets, struct.extensions, struct.version):
            for name in [struct.name] + struct.aliases:
                target_structs.setdefault(getStructNameWithoutVendorTag(vk, name), struct.name)

    promoted: dict[str, str] = {}
    for struct in vk.extensions[ext_name].structs:
        if _isDefinedByPromotionTargets(vk, targets, struct.extensions, struct.version):
            continue
        for name in [struct.name] + struct.aliases:
            target = target_structs.get(getStructNameWithoutVendorTag(vk, name))
            if target is not None and target != struct.name:
                promoted[struct.name] = target
                break
    return promoted


def getStructDefiningExtensions(vk: VulkanObject, struct_name: str) -> list[str]:
    """Retrieves extension names defining a structure from vk.xml / vulkan_object."""
    exts = set()

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if struct_obj:
        if hasattr(struct_obj, 'definingRequirements') and struct_obj.definingRequirements:
            exts.update(struct_obj.definingRequirements.keys())
        if hasattr(struct_obj, 'extensions') and struct_obj.extensions:
            exts.update(struct_obj.extensions)

    if hasattr(vk, 'aliasTypeRequirements') and struct_name in vk.aliasTypeRequirements:
        exts.update(vk.aliasTypeRequirements[struct_name].keys())

    if hasattr(vk, 'extensions'):
        for e_name, e_obj in vk.extensions.items():
            e_structs = getattr(e_obj, 'structs', {})
            if isinstance(e_structs, (dict, list, set)) and struct_name in e_structs:
                exts.add(e_name)
            e_features = getattr(e_obj, 'features', {})
            if isinstance(e_features, (dict, list, set)) and struct_name in e_features:
                exts.add(e_name)

    return [e for e in exts if hasattr(vk, 'extensions') and e in vk.extensions]


def is_extension_struct_name(vk: VulkanObject, struct_name: str) -> bool:
    """Returns True if struct_name has a vendor or extension suffix (e.g. KHR, EXT, NV, AMD)."""
    if struct_name.endswith("KHR") or struct_name.endswith("EXT"):
        return True
    if hasattr(vk, 'extensions'):
        for ext_name in vk.extensions.keys():
            parts = ext_name.split('_')
            if len(parts) >= 2:
                tag = parts[1]
                if tag and struct_name.endswith(tag):
                    return True
    return False


def getUndeclaredStructExtension(vk: VulkanObject, struct_name: str, api_version: VK_VERSION, enabled_exts: set[str]) -> str | None:
    """
    Returns the extension defining the extension structure struct_name when none of the extensions defining this
    structure name is in enabled_exts, or None when the structure is declared. The structure names are defined as
    vk.xml requires them:
    - A core structure, required by a Vulkan version, is declared, getStructCoreVersion() checks its Vulkan version.
    - An alias of a core structure, e.g. VkPhysicalDeviceVariablePointerFeatures, is declared from this Vulkan version.
    - The extension name of a structure, e.g. VkPhysicalDeviceMultiviewFeaturesKHR, requires its extension, even when
      the extension was promoted to core at or below api_version: the core structure has a name without the suffix.
    - The structure of an extension promoted without it, e.g. VkPhysicalDevice4444FormatsFeaturesEXT, isn't core and
      always requires its extension.
    """
    struct_obj = vk.structs.get(struct_name)
    if struct_obj is not None:
        if any(requirement.startswith('VK_VERSION_') for requirement in (struct_obj.definingRequirements or {})):
            return None
    else:
        for requirement in getattr(vk, 'aliasTypeRequirements', {}).get(struct_name, {}):
            version = VK_VERSION.from_string(requirement)
            if version != VK_VERSION.NONE and api_version >= version:
                return None

    def_exts = getStructNameDefiningExtensions(vk, struct_name)
    if not def_exts or any(ext_name in enabled_exts for ext_name in def_exts):
        return None
    return def_exts[0]


def getStructNameDefiningExtensions(vk: VulkanObject, struct_name: str) -> list[str]:
    """
    Returns the extensions defining the structure name struct_name, sorted: the extensions of a structure for its
    name, the extensions requiring an alias of a structure for the alias.
    """
    struct_obj = vk.structs.get(struct_name)
    if struct_obj is not None:
        def_exts = set(struct_obj.extensions or []) | set((struct_obj.definingRequirements or {}).keys())
    else:
        def_exts = set(getattr(vk, 'aliasTypeRequirements', {}).get(struct_name, {}).keys())
    return sorted(ext_name for ext_name in def_exts if ext_name in vk.extensions)


def getCapabilityDefiningExtensions(vk: VulkanObject, path: tuple[str, ...]) -> list[str]:
    """
    Returns the extensions defining a capability of a capability block, by its path as getUndeclaredCapabilities()
    returns it: a format ('formats', format), or a structure ('features', struct), ('formats', format, struct).
    """
    if path[0] == 'formats' and len(path) == 2:
        return getFormatDefiningExtensions(vk, path[1])[0]
    return getStructNameDefiningExtensions(vk, path[-1])


_format_names_cache: dict[int, dict[str, tuple[list[str], str, list[str]]]] = {}


def _getFormatNames(vk: VulkanObject) -> dict[str, tuple[list[str], str, list[str]]]:
    """Returns, by format name and alias, the defining extensions, the name and the aliases of each VkFormat format."""
    formats = _format_names_cache.get(id(vk))
    if formats is None:
        formats = {}
        vk_format = vk.enums.get('VkFormat')
        for field in (vk_format.fields if vk_format else []):
            entry = (sorted(field.extensions or []), field.name, list(field.aliases or []))
            formats[field.name] = entry
            for alias in field.aliases or []:
                formats[alias] = entry
        _format_names_cache[id(vk)] = formats
    return formats


def getFormatDefiningExtensions(vk: VulkanObject, format_name: str) -> tuple[list[str], bool]:
    """
    Returns the extensions defining the format format_name, and whether format_name is the alias of the format. The
    formats of Vulkan 1.0 and the unknown formats have no defining extensions. The format of an extension promoted to
    core is named without the extension suffix, its alias is the extension name of the format, e.g. with the EXT suffix.
    """
    entry = _getFormatNames(vk).get(format_name)
    if entry is None:
        return [], False
    def_exts, name, _ = entry
    return list(def_exts), name != format_name


def getFormatAliasNames(vk: VulkanObject, format_name: str) -> list[str]:
    """Returns all the names of the format format_name, its name followed by its aliases, or [format_name] for an unknown format."""
    entry = _getFormatNames(vk).get(format_name)
    if entry is None:
        return [format_name]
    _, name, aliases = entry
    return [name] + aliases


def getFormatPreferredName(vk: VulkanObject, format_name: str, api_version: VK_VERSION) -> str:
    """
    Returns the name a profile targeting api_version should use for the format format_name: the vk.xml name of the
    format, or, when it is the core name of a format promoted to core above api_version, its extension name.
    """
    names = getFormatAliasNames(vk, format_name)
    if len(names) == 1:
        return names[0]
    def_exts, _ = getFormatDefiningExtensions(vk, names[0])
    promoted_versions = [
        VK_VERSION.from_string(target)
        for ext_name in def_exts for target in getExtensionPromotedTo(vk, ext_name)
    ]
    promoted_versions = [version for version in promoted_versions if version != VK_VERSION.NONE]
    if promoted_versions and not any(api_version >= version for version in promoted_versions):
        return names[1]
    return names[0]


def getUndeclaredFormatExtension(vk: VulkanObject, format_name: str, api_version: VK_VERSION, enabled_exts: set[str]) -> str | None:
    """
    Returns the extension defining the format format_name when none of its defining extensions is in enabled_exts and
    format_name isn't the core name of the format at api_version, or None when the format is declared. The extension
    name of a format promoted to core, e.g. with the EXT suffix, requires its extension.
    """
    def_exts, is_alias = getFormatDefiningExtensions(vk, format_name)
    if not def_exts:
        return None
    for ext_name in def_exts:
        if ext_name in enabled_exts:
            return None
        if is_alias:
            continue
        for promoted_target in getExtensionPromotedTo(vk, ext_name):
            promoted_version = VK_VERSION.from_string(promoted_target)
            if promoted_version != VK_VERSION.NONE and api_version >= promoted_version:
                return None
    return def_exts[0]


def getUndeclaredCapabilities(vk: VulkanObject, block: dict, api_version: VK_VERSION, enabled_exts: set[str]) -> list[tuple[tuple[str, ...], str]]:
    """
    Returns the capabilities of a capability block whose defining extension isn't declared in enabled_exts nor core at
    api_version, as (path, extension): the feature and property structures ('features', struct), ('properties', struct),
    the formats ('formats', format) and the structures of the formats ('formats', format, struct).
    """
    undeclared = []
    for category in ('features', 'properties'):
        for struct_name in (block.get(category) or {}):
            ext_name = getUndeclaredStructExtension(vk, struct_name, api_version, enabled_exts)
            if ext_name is not None:
                undeclared.append(((category, struct_name), ext_name))

    for format_name, format_structs in (block.get('formats') or {}).items():
        ext_name = getUndeclaredFormatExtension(vk, format_name, api_version, enabled_exts)
        if ext_name is not None:
            undeclared.append((('formats', format_name), ext_name))
            continue
        for struct_name in (format_structs if isinstance(format_structs, dict) else {}):
            ext_name = getUndeclaredStructExtension(vk, struct_name, api_version, enabled_exts)
            if ext_name is not None:
                undeclared.append((('formats', format_name, struct_name), ext_name))
    return undeclared


def getStructCoreVersion(vk: VulkanObject, struct_name: str) -> VK_VERSION:
    """Returns the VK_VERSION where a structure was introduced into core Vulkan."""
    bundle_ver = get_bundle_structure_core_version(struct_name)
    if bundle_ver != VK_VERSION.NONE:
        return bundle_ver

    if is_extension_struct_name(vk, struct_name):
        return VK_VERSION.NONE

    # 1. Query core feature and property requirements in vk.versions
    if hasattr(vk, 'versions'):
        for ver_name, ver_obj in vk.versions.items():
            ver_enum = VK_VERSION.from_string(ver_name)
            if ver_enum == VK_VERSION.NONE:
                continue

            for req in getattr(ver_obj, 'featureRequirement', []) or []:
                if getattr(req, 'struct', None) == struct_name:
                    return ver_enum

            for req in getattr(ver_obj, 'propertyRequirement', []) or []:
                req_struct = getattr(req, 'struct', None)
                if req_struct == struct_name:
                    return ver_enum
                if req_struct in ('VkPhysicalDeviceLimits', 'VkPhysicalDeviceSparseProperties') and struct_name == 'VkPhysicalDeviceProperties':
                    return ver_enum

    # 2. Check structure object definedByVersion or version attribute
    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if struct_obj:
        def_ver = getattr(struct_obj, 'definedByVersion', None)
        if def_ver is not None and def_ver != VK_VERSION.NONE:
            return VK_VERSION.from_string(def_ver) if not isinstance(def_ver, VK_VERSION) else def_ver

        obj_ver = getattr(struct_obj, 'version', None)
        if obj_ver:
            ver_enum = VK_VERSION.from_string(obj_ver)
            if ver_enum != VK_VERSION.NONE:
                return ver_enum

    # 3. Check defining extension promotion targets
    def_exts = getStructDefiningExtensions(vk, struct_name)
    for ext_name in def_exts:
        promoted_targets = getExtensionPromotedTo(vk, ext_name)
        for target in promoted_targets:
            p_ver = VK_VERSION.from_string(target)
            if p_ver != VK_VERSION.NONE:
                return p_ver

    return VK_VERSION.NONE


def is_extension_promoted_to_version(vk: VulkanObject, ext_name: str, version: VK_VERSION) -> bool:
    """Returns True if extension ext_name was promoted to or before core version."""
    promoted_targets = getExtensionPromotedTo(vk, ext_name)
    for target in promoted_targets:
        p_ver = VK_VERSION.from_string(target)
        if p_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and p_ver <= version:
            return True
    return False


def are_structs_aliases_for_version(vk: VulkanObject, version: VK_VERSION, struct1: str, struct2: str) -> bool:
    """Returns True if struct1 and struct2 are equivalent aliases under version."""
    if struct1 == struct2:
        return True

    if not hasattr(vk, '_struct_aliases_for_ver_cache'):
        vk._struct_aliases_for_ver_cache = {}

    cache_key = (version, struct1, struct2)
    if cache_key in vk._struct_aliases_for_ver_cache:
        return vk._struct_aliases_for_ver_cache[cache_key]

    s1_obj = vk.structs.get(struct1) or getStructByName(vk.structs, struct1)
    if s1_obj and hasattr(s1_obj, 'aliases') and struct2 in getattr(s1_obj, 'aliases', []):
        vk._struct_aliases_for_ver_cache[cache_key] = True
        return True

    s2_obj = vk.structs.get(struct2) or getStructByName(vk.structs, struct2)
    if s2_obj and hasattr(s2_obj, 'aliases') and struct1 in getattr(s2_obj, 'aliases', []):
        vk._struct_aliases_for_ver_cache[cache_key] = True
        return True

    res = False
    if s1_obj and hasattr(s1_obj, 'members') and s1_obj.members:
        sample_member = s1_obj.members[0].name
        valid_aliases = gatherDependentCapabilityAliases(vk, version, StructCapabilityAlias(struct1, sample_member))
        if any(isinstance(alias, StructCapabilityAlias) and alias.struct == struct2 for alias in valid_aliases):
            res = True

    if not res and s2_obj and hasattr(s2_obj, 'members') and s2_obj.members:
        sample_member = s2_obj.members[0].name
        valid_aliases = gatherDependentCapabilityAliases(vk, version, StructCapabilityAlias(struct2, sample_member))
        if any(isinstance(alias, StructCapabilityAlias) and alias.struct == struct1 for alias in valid_aliases):
            res = True

    vk._struct_aliases_for_ver_cache[cache_key] = res
    return res


def get_struct_rank(vk: VulkanObject, version: VK_VERSION, struct_name: str) -> int:
    """Ranks structure promotion status relative to version (3 = supported core, 2 = extension, 1 = unsupported core)."""
    if not hasattr(vk, '_struct_rank_cache'):
        vk._struct_rank_cache = {}

    cache_key = (version, struct_name)
    if cache_key in vk._struct_rank_cache:
        return vk._struct_rank_cache[cache_key]

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)

    is_alias = False
    if struct_obj and hasattr(struct_obj, 'name') and struct_name != struct_obj.name:
        is_alias = True

    core_ver = getStructCoreVersion(vk, struct_name)
    rank = 2
    if core_ver != VK_VERSION.NONE and not is_alias:
        if version != VK_VERSION.NONE and core_ver <= version:
            rank = 3
        else:
            rank = 1

    vk._struct_rank_cache[cache_key] = rank
    return rank


def get_required_extensions_for_struct(vk: VulkanObject, struct_name: str, version: VK_VERSION) -> set[str]:
    """Retrieves all non-promoted extensions required to enable struct_name for version."""
    if not hasattr(vk, '_req_exts_for_struct_cache'):
        vk._req_exts_for_struct_cache = {}

    cache_key = (struct_name, version)
    if cache_key in vk._req_exts_for_struct_cache:
        return vk._req_exts_for_struct_cache[cache_key]

    req_exts = set()

    struct_names = [struct_name]
    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if struct_obj and hasattr(struct_obj, 'aliases'):
        for alias in struct_obj.aliases:
            if alias not in struct_names:
                struct_names.append(alias)

    for s_name in struct_names:
        s_obj = vk.structs.get(s_name) or getStructByName(vk.structs, s_name)
        if s_obj:
            def_ver = getattr(s_obj, 'definedByVersion', None)
            if def_ver is not None and def_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and def_ver <= version:
                continue

        def_exts = getStructDefiningExtensions(vk, s_name)
        for ext_name in def_exts:
            promoted_targets = getExtensionPromotedTo(vk, ext_name)
            promoted_to_core = False
            for target in promoted_targets:
                p_ver = VK_VERSION.from_string(target)
                if p_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and p_ver <= version:
                    promoted_to_core = True
                    break

            if not promoted_to_core:
                req_exts.add(ext_name)

    vk._req_exts_for_struct_cache[cache_key] = req_exts
    return req_exts


def is_struct_covered_by_bundle(vk: VulkanObject, bundle_name: str, struct_name: str) -> bool:
    """Returns True if struct_name's members are a subset of bundle_name's members."""
    if struct_name == bundle_name or is_bundle_structure(struct_name):
        return False

    bundle_obj = vk.structs.get(bundle_name) or getStructByName(vk.structs, bundle_name)
    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)

    if not bundle_obj or not struct_obj:
        return False

    bundle_members = {m.name for m in getattr(bundle_obj, 'members', [])}
    struct_members = {m.name for m in getattr(struct_obj, 'members', []) if m.name not in ('sType', 'pNext')}

    if not struct_members:
        return False

    return struct_members.issubset(bundle_members)


def is_property_struct_covered_by_bundle(vk: VulkanObject, bundle_name: str, struct_name: str) -> bool:
    """Checks if all property members of struct_name are covered or aliased in bundle_name."""
    if is_struct_covered_by_bundle(vk, bundle_name, struct_name):
        return True

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    bundle_obj = vk.structs.get(bundle_name) or getStructByName(vk.structs, bundle_name)

    if not struct_obj or not bundle_obj:
        return False

    bundle_members = {m.name for m in getattr(bundle_obj, 'members', [])}
    for member in getattr(struct_obj, 'members', []):
        if member.name in ('sType', 'pNext'):
            continue

        if member.name in bundle_members:
            continue

        query_id = StructCapabilityAlias(struct_name, member.name)
        aliases = gatherCapabilityAliases(vk, query_id)
        is_aliased_in_bundle = any(
            isinstance(a, StructCapabilityAlias) and a.struct == bundle_name
            for a in aliases
        )
        if not is_aliased_in_bundle:
            return False

    return True


def get_struct_vendor_priority(vk: VulkanObject, struct_name: str) -> int:
    """
    Returns precedence tier (lower value = higher precedence):
    0: Core (no vendor/ext suffix)
    1: KHR extension (*KHR)
    2: EXT extension (*EXT)
    3: Vendor extension (*NV, *AMD, *QCOM, *ARM, etc.)
    """
    if not is_extension_struct_name(vk, struct_name):
        return 0
    if struct_name.endswith("KHR"):
        return 1
    if struct_name.endswith("EXT"):
        return 2
    return 3


def getStructVendorTag(vk: VulkanObject, struct_name: str) -> str:
    """Returns the vendor tag struct_name ends with (e.g. KHR, EXT, NV, AMDX), or '' for a core structure name."""
    return next((tag for tag in sorted(vk.vendorTags, key = len, reverse = True) if struct_name.endswith(tag)), '')


def getStructNameWithoutVendorTag(vk: VulkanObject, struct_name: str) -> str:
    """Returns struct_name without its vendor tag, e.g. VkPhysicalDeviceCooperativeVectorFeatures for VkPhysicalDeviceCooperativeVectorFeaturesNV."""
    tag = getStructVendorTag(vk, struct_name)
    return struct_name[:-len(tag)] if tag else struct_name


def are_structs_promoted_identically(vk: VulkanObject, struct1: str, struct2: str) -> bool:
    """Returns True if struct1 and struct2 are names of the same structure, one being an alias of the other.

    An extension promoted identically, e.g. VK_NV_compute_shader_derivatives to VK_KHR_compute_shader_derivatives, makes its
    structures aliases of the promoted ones. An extension promoted differently, e.g. VK_NV_cooperative_vector to
    VK_EXT_cooperative_vector, defines new structures, e.g. VkPhysicalDeviceCooperativeVectorFeaturesEXT has a member
    VkPhysicalDeviceCooperativeVectorFeaturesNV doesn't have.
    """
    struct1_obj = getStructByName(vk.structs, struct1)
    struct2_obj = getStructByName(vk.structs, struct2)
    return struct1_obj is not None and struct1_obj is struct2_obj


def gatherStructsDifferingByVendorTag(vk: VulkanObject) -> dict[str, dict[str, list[str]]]:
    """Gathers the structures whose names, aliases included, differ only by their vendor tag but which aren't aliases of each other.

    These are typically structures of extensions promoted differently, see are_structs_promoted_identically(), e.g.
    VkPhysicalDeviceCooperativeVectorFeaturesNV and VkPhysicalDeviceCooperativeVectorFeaturesEXT, while
    VkPhysicalDeviceComputeShaderDerivativesFeaturesNV, an alias of VkPhysicalDeviceComputeShaderDerivativesFeaturesKHR, isn't gathered.

    Returns, by structure name without vendor tag, the names with that name without vendor tag of each structure, keyed by the
    name of the structure that isn't an alias. The structures are in VulkanObject order.
    """
    names_by_base_name: dict[str, dict[str, list[str]]] = {}
    for struct in vk.structs.values():
        for name in [struct.name] + struct.aliases:
            base_name = getStructNameWithoutVendorTag(vk, name)
            names_by_base_name.setdefault(base_name, {}).setdefault(struct.name, []).append(name)
    return { base_name: names_by_struct for base_name, names_by_struct in names_by_base_name.items() if len(names_by_struct) > 1 }


def should_remove_struct_a_in_favor_of_b(vk: VulkanObject, version: VK_VERSION, struct_a: str, struct_b: str) -> bool:
    """Determines whether struct_a should be removed in favor of struct_b based on rank, vendor tier, and name."""
    rank_a = get_struct_rank(vk, version, struct_a)
    rank_b = get_struct_rank(vk, version, struct_b)

    if rank_a < rank_b:
        return True
    elif rank_a > rank_b:
        return False

    tier_a = get_struct_vendor_priority(vk, struct_a)
    tier_b = get_struct_vendor_priority(vk, struct_b)

    if tier_a > tier_b:
        return True
    elif tier_a < tier_b:
        return False

    return struct_a > struct_b


def _get_alias_key(alias_id: CapabilityAlias):
    """Converts a CapabilityAlias object into a hashable tuple key for caching."""
    if isinstance(alias_id, StructCapabilityAlias):
        return ('struct', alias_id.struct, alias_id.member)
    elif isinstance(alias_id, ExtensionCapabilityAlias):
        return ('ext', alias_id.name)
    return str(alias_id)


def gatherCapabilityAliases(vk: VulkanObject, alias_id: CapabilityAlias) -> list[CapabilityAlias]:
    alias_key = _get_alias_key(alias_id)
    if not hasattr(vk, '_capability_aliases_cache'):
        vk._capability_aliases_cache = {}
    if alias_key in vk._capability_aliases_cache:
        return vk._capability_aliases_cache[alias_key]

    canonical_key = None

    if isinstance(alias_id, StructCapabilityAlias):
        struct_obj = getStructByName(vk.structs, alias_id.struct)
        canonical_struct = struct_obj.name if struct_obj else alias_id.struct
        canonical_key = (canonical_struct, alias_id.member)
        
        if canonical_struct in vk.structs:
            for member in vk.structs[canonical_struct].members:
                if member.name == alias_id.member:
                    cap_alias = getattr(member, 'capabilityAlias', None)
                    if isinstance(cap_alias, StructCapabilityAlias):
                        target_struct_obj = getStructByName(vk.structs, cap_alias.struct)
                        canonical_key = (target_struct_obj.name if target_struct_obj else cap_alias.struct, cap_alias.member)
                    break
    
    elif isinstance(alias_id, ExtensionCapabilityAlias):
        for struct_name, struct_obj in vk.structs.items():
            for member in struct_obj.members:
                cap_alias = getattr(member, 'capabilityAlias', None)
                if isinstance(cap_alias, ExtensionCapabilityAlias) and cap_alias.name == alias_id.name:
                    canonical_key = (struct_name, member.name)
                    break
            if canonical_key:
                break
        
        if not canonical_key:
            vk._capability_aliases_cache[alias_key] = []
            return []

    aliases = []
    for struct_name, struct_obj in vk.structs.items():
        for member in struct_obj.members:
            cap_alias = getattr(member, 'capabilityAlias', None)
            if isinstance(cap_alias, StructCapabilityAlias):
                target_struct_obj = getStructByName(vk.structs, cap_alias.struct)
                current_key = (target_struct_obj.name if target_struct_obj else cap_alias.struct, cap_alias.member)
            else:
                current_key = (struct_name, member.name)

            if current_key == canonical_key:
                item = StructCapabilityAlias(struct_name, member.name)
                if item not in aliases:
                    aliases.append(item)

                for alias_struct in struct_obj.aliases:
                    alias_item = StructCapabilityAlias(alias_struct, member.name)
                    if alias_item not in aliases:
                        aliases.append(alias_item)

                if isinstance(cap_alias, ExtensionCapabilityAlias) and cap_alias.name in vk.extensions:
                    ext_item = ExtensionCapabilityAlias(cap_alias.name)
                    if ext_item not in aliases:
                        aliases.append(ext_item)

    result = [item for item in aliases if item != alias_id]
    vk._capability_aliases_cache[alias_key] = result
    return result


def gatherDependentCapabilityAliases(vk: VulkanObject, version: VK_VERSION, alias_id: CapabilityAlias) -> list[CapabilityAlias]:
    cache_key = (version, _get_alias_key(alias_id))
    if not hasattr(vk, '_dependent_capability_aliases_cache'):
        vk._dependent_capability_aliases_cache = {}
    if cache_key in vk._dependent_capability_aliases_cache:
        return vk._dependent_capability_aliases_cache[cache_key]

    aliases = gatherCapabilityAliases(vk, alias_id)
    target_ver_tuple = _parse_version_tuple(version)

    if target_ver_tuple == (0, 0):
        vk._dependent_capability_aliases_cache[cache_key] = aliases
        return aliases

    filtered_aliases = []
    for alias in aliases:
        if isinstance(alias, StructCapabilityAlias):
            struct_core_ver = getStructCoreVersion(vk, alias.struct)
            if struct_core_ver != VK_VERSION.NONE and version < struct_core_ver:
                continue

        if isinstance(alias, ExtensionCapabilityAlias):
            if alias.name in vk.extensions:
                ext = vk.extensions[alias.name]
                promoted_core_ver = _get_promoted_core_version(vk, ext.promotedTo)
                if promoted_core_ver is not None and target_ver_tuple >= promoted_core_ver:
                    continue

        filtered_aliases.append(alias)

    vk._dependent_capability_aliases_cache[cache_key] = filtered_aliases
    return filtered_aliases


def _parse_version_tuple(v) -> tuple[int, int]:
    if v is None:
        return (0, 0)
    s = str(getattr(v, 'name', v))
    nums = re.findall(r'\d+', s)
    if len(nums) >= 2:
        return (int(nums[0]), int(nums[1]))
    elif len(nums) == 1:
        return (int(nums[0]), 0)
    return (0, 0)

def _get_promoted_core_version(vk: VulkanObject, promoted_to_str: str | None) -> tuple[int, int] | None:
    if not promoted_to_str:
        return None
    if hasattr(vk, 'versions') and promoted_to_str in vk.versions:
        return _parse_version_tuple(promoted_to_str)
    if promoted_to_str.startswith("VK_VERSION_") or promoted_to_str.startswith("VK_API_VERSION_"):
        return _parse_version_tuple(promoted_to_str)
    return None

def gatherDependentCapabilityAliases2(vk: VulkanObject, version: VK_VERSION, alias_id: CapabilityAlias) -> list[CapabilityAlias]:
    aliases = gatherCapabilityAliases(vk, alias_id)
    target_ver_tuple = _parse_version_tuple(version)

    filtered_aliases = []
    for alias in aliases:
        ext_names = set()

        if isinstance(alias, ExtensionCapabilityAlias):
            ext_names.add(alias.name)

        elif isinstance(alias, StructCapabilityAlias):
            struct_name = alias.struct

            if hasattr(vk, 'aliasTypeRequirements') and struct_name in vk.aliasTypeRequirements:
                ext_names.update(vk.aliasTypeRequirements[struct_name].keys())
            elif struct_name in vk.structs:
                struct_obj = vk.structs[struct_name]
                if getattr(struct_obj, 'definingRequirements', None):
                    ext_names.update(struct_obj.definingRequirements.keys())
                elif getattr(struct_obj, 'extensions', None):
                    ext_names.update(struct_obj.extensions)
            else:
                struct_obj = getStructByName(vk.structs, struct_name)
                if struct_obj:
                    if getattr(struct_obj, 'definingRequirements', None):
                        ext_names.update(struct_obj.definingRequirements.keys())
                    elif getattr(struct_obj, 'extensions', None):
                        ext_names.update(struct_obj.extensions)

        is_promoted_to_core = False
        for ext_name in ext_names:
            if ext_name in vk.extensions:
                ext = vk.extensions[ext_name]
                promoted_core_ver = _get_promoted_core_version(vk, ext.promotedTo)
                if promoted_core_ver is not None and promoted_core_ver <= target_ver_tuple:
                    is_promoted_to_core = True
                    break

        if not is_promoted_to_core:
            filtered_aliases.append(alias)

    return filtered_aliases


def findExtensionVersion(vk: VulkanObject, extension_name: str) -> int:
    if extension_name in vk.extensions:
        return vk.extensions[extension_name].specVersionValue
    else:
        return 0


def gatherDependentExtensions(
    vk: VulkanObject, 
    version: VK_VERSION, 
    ignore_extension_versions: bool, 
    extensions: dict[str, int],
    profile_name: str = ""
) -> dict[str, int]:
    result = {}
    
    for extension in extensions:
        if extension not in vk.extensions:
            profile_ctx = f"Profile '{profile_name}': " if profile_name else ""
            logging.error(f'{profile_ctx}{extension} is not part of vk.xml, discarding')
            continue
        
        extension_data = vk.extensions[extension]
        depend_extensions = collectExtensions(version, extension_data.depends, extension, profile_name)
    
        for depend_extension in depend_extensions:
            if depend_extension not in result:
                if ignore_extension_versions:
                    result[depend_extension] = 1
                else:
                    result[depend_extension] = findExtensionVersion(vk, depend_extension)
            
        if extension not in result:
            if ignore_extension_versions:
                result[extension] = 1
            else:
                result[extension] = extension_data.specVersionValue
    
    return result


def gatherDynamicStructs(vk: VulkanObject):
    discovered = set()
    for struct_name, struct_def in vk.structs.items():
        for member in struct_def.members:
            if member.pointer and member.length is not None:
                discovered.add(struct_name)
    return sorted(list(discovered))

def gatherPromotedExtensionsForVersion(vk: VulkanObject, target_version: VK_VERSION) -> dict[str, int]:
    promoted_exts = {}
    if target_version == VK_VERSION.NONE:
        return promoted_exts

    for ext_name, ext_obj in vk.extensions.items():
        promoted_to = getattr(ext_obj, 'promotedTo', None) or getattr(ext_obj, 'promoted_to', None)
        if promoted_to:
            promoted_ver = VK_VERSION.from_string(promoted_to)
            if promoted_ver != VK_VERSION.NONE and target_version >= promoted_ver:
                spec_version = getattr(ext_obj, 'specVersionValue', None) or findExtensionVersion(vk, ext_name) or 1
                promoted_exts[ext_name] = spec_version

    return promoted_exts

def gatherPromotedExtensionsForExactVersion(vk: VulkanObject, exact_version: VK_VERSION) -> dict[str, int]:
    promoted_exts = {}
    if exact_version == VK_VERSION.NONE:
        return promoted_exts

    for ext_name, ext_obj in vk.extensions.items():
        promoted_to = getattr(ext_obj, 'promotedTo', None) or getattr(ext_obj, 'promoted_to', None)
        if promoted_to:
            promoted_ver = VK_VERSION.from_string(promoted_to)
            if promoted_ver == exact_version:
                spec_version = getattr(ext_obj, 'specVersionValue', None) or findExtensionVersion(vk, ext_name) or 1
                promoted_exts[ext_name] = spec_version

    return promoted_exts

def gatherRequiredFeaturesForVersion(vk: VulkanObject, target_version: VK_VERSION) -> dict[str, dict[str, bool]]:
    required_features: dict[str, dict[str, bool]] = {}
    if target_version == VK_VERSION.NONE:
        return required_features

    for ver_name, ver_obj in vk.versions.items():
        ver = VK_VERSION.from_string(ver_name)
        if ver != VK_VERSION.NONE and target_version >= ver:
            req_features = getattr(ver_obj, 'requiredFeatures', None) or getattr(ver_obj, 'required_features', None)
            if req_features:
                if isinstance(req_features, dict):
                    for struct_name, feat_dict in req_features.items():
                        required_features.setdefault(struct_name, {}).update(feat_dict)
                elif isinstance(req_features, list):
                    for feat in req_features:
                        struct_name = getattr(feat, 'struct', None) or getattr(feat, 'struct_name', None)
                        feat_name = getattr(feat, 'name', None) or getattr(feat, 'feature_name', None)
                        if struct_name and feat_name:
                            required_features.setdefault(struct_name, {})[feat_name] = True

            reqs = getattr(ver_obj, 'requirements', None) or []
            for req in reqs:
                features = getattr(req, 'features', None) or getattr(req, 'requiredFeatures', None) or []
                for feat in features:
                    struct_name = getattr(feat, 'struct', None) or getattr(feat, 'struct_name', None)
                    feat_name = getattr(feat, 'name', None) or getattr(feat, 'feature_name', None)
                    if struct_name and feat_name:
                        required_features.setdefault(struct_name, {})[feat_name] = True

    return required_features

def isStructExtensionEnabled(vk: VulkanObject, struct_name: str, version: VK_VERSION, enabled_exts: set[str]) -> bool:
    req_keys = set()

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if struct_obj:
        if hasattr(struct_obj, 'definingRequirements') and struct_obj.definingRequirements:
            req_keys.update(struct_obj.definingRequirements.keys())
        elif hasattr(struct_obj, 'extensions') and struct_obj.extensions:
            req_keys.update(struct_obj.extensions)

    if hasattr(vk, 'aliasTypeRequirements') and struct_name in vk.aliasTypeRequirements:
        req_keys.update(vk.aliasTypeRequirements[struct_name].keys())

    if struct_obj and hasattr(struct_obj, 'aliases'):
        for alias in struct_obj.aliases:
            if hasattr(vk, 'aliasTypeRequirements') and alias in vk.aliasTypeRequirements:
                req_keys.update(vk.aliasTypeRequirements[alias].keys())

    if not req_keys:
        return True

    for req in req_keys:
        if req.startswith("VK_VERSION_") or req.startswith("VK_API_VERSION_"):
            ver = VK_VERSION.from_string(req)
            if ver != VK_VERSION.NONE and version != VK_VERSION.NONE and version >= ver:
                return True

        if req in enabled_exts:
            return True

        ext_obj = vk.extensions.get(req)
        if ext_obj and getattr(ext_obj, 'promotedTo', None):
            promoted_ver = VK_VERSION.from_string(ext_obj.promotedTo)
            if promoted_ver != VK_VERSION.NONE and version != VK_VERSION.NONE and version >= promoted_ver:
                return True

    return False

def evaluateFeatureDepends(
    vk: VulkanObject,
    depends_expr: str | None, 
    api_version: VK_VERSION, 
    enabled_exts: set[str], 
    enabled_features: set[tuple[str, str]]
) -> bool:
    if not depends_expr:
        return True

    def is_symbol_enabled(token: str) -> bool:
        token = token.strip()

        # Handle negation operator '!'
        if token.startswith("!"):
            return not is_symbol_enabled(token[1:])

        if "::" in token:
            parts = token.split("::")
            struct_name, member_name = parts[0].strip(), parts[1].strip()

            # Direct check
            if (struct_name, member_name) in enabled_features:
                return True

            # Capability alias resolution
            query_id = StructCapabilityAlias(struct_name, member_name)
            aliases = gatherCapabilityAliases(vk, query_id)
            for alias in aliases:
                if isinstance(alias, StructCapabilityAlias):
                    if (alias.struct, alias.member) in enabled_features:
                        return True
            return False

        if token.startswith("VK_VERSION_") or token.startswith("VK_API_VERSION_") or (token and token[0].isdigit()):
            ver = VK_VERSION.from_string(token)
            if ver != VK_VERSION.NONE:
                return api_version != VK_VERSION.NONE and api_version >= ver

        if token in enabled_exts:
            return True

        return False

    return evalExpression(depends_expr, is_symbol_enabled)

def is_any_feature_enabled(
    vk: VulkanObject, 
    struct_name: str, 
    fields: list[str], 
    enabled_features: set[tuple[str, str]]
) -> bool:
    """Checks if any feature in fields or its aliases is present in enabled_features."""
    for field_name in fields:
        query_id = StructCapabilityAlias(struct_name, field_name)
        aliases = [query_id] + gatherCapabilityAliases(vk, query_id)
        for alias in aliases:
            if isinstance(alias, StructCapabilityAlias):
                if (alias.struct, alias.member) in enabled_features:
                    return True
    return False

def gatherSatisfiedCoreRequiredFeaturesForVersion(
    vk: VulkanObject, 
    exact_ver: VK_VERSION,
    api_version: VK_VERSION, 
    enabled_exts: set[str], 
    enabled_features: set[tuple[str, str]]
) -> tuple[dict[str, dict[str, bool]], list[dict]]:
    satisfied_features: dict[str, dict[str, bool]] = {}
    or_disjunctions: list[dict] = []

    if exact_ver == VK_VERSION.NONE or api_version == VK_VERSION.NONE or exact_ver > api_version:
        return satisfied_features, or_disjunctions

    ver_obj = vk.versions.get(exact_ver.value)
    if not ver_obj:
        return satisfied_features, or_disjunctions

    for req in getattr(ver_obj, 'featureRequirement', []) or []:
        if evaluateFeatureDepends(vk, req.depends, api_version, enabled_exts, enabled_features):
            fields = [f.strip() for f in req.field.split(',')] if req.field else []
            if len(fields) > 1:
                if is_any_feature_enabled(vk, req.struct, fields, enabled_features):
                    continue
                else:
                    or_disjunctions.append({
                        "struct": req.struct,
                        "fields": fields,
                        "ver": exact_ver,
                        "depends": req.depends
                    })
                    continue
            for field_name in fields:
                satisfied_features.setdefault(req.struct, {})[field_name] = True

    return satisfied_features, or_disjunctions


def gatherSatisfiedExtensionRequiredFeatures(
    vk: VulkanObject, 
    ext_name: str, 
    api_version: VK_VERSION, 
    enabled_exts: set[str], 
    enabled_features: set[tuple[str, str]]
) -> tuple[dict[str, dict[str, bool]], list[dict]]:
    satisfied_features: dict[str, dict[str, bool]] = {}
    or_disjunctions: list[dict] = []

    if ext_name not in vk.extensions:
        return satisfied_features, or_disjunctions

    ext_obj = vk.extensions[ext_name]
    for req in getattr(ext_obj, 'featureRequirement', []):
        if evaluateFeatureDepends(vk, req.depends, api_version, enabled_exts, enabled_features):
            fields = [f.strip() for f in req.field.split(',')] if req.field else []
            if len(fields) > 1:
                if is_any_feature_enabled(vk, req.struct, fields, enabled_features):
                    continue
                else:
                    or_disjunctions.append({
                        "struct": req.struct,
                        "fields": fields,
                        "ext": ext_name,
                        "depends": req.depends
                    })
                    continue
            for field_name in fields:
                satisfied_features.setdefault(req.struct, {})[field_name] = True

    return satisfied_features, or_disjunctions


def is_member_list_or_bitmask(vk: VulkanObject, struct_name: str, member_name: str) -> bool:
    """Dynamically queries VulkanObject to determine if struct_name::member_name is an array, pointer, or bitmask type."""
    if not vk or not hasattr(vk, 'structs'):
        return False

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if not struct_obj or not hasattr(struct_obj, 'members'):
        return False

    member_obj = getMemberByName(struct_obj, member_name)
    if not member_obj:
        return False

    # Check if member is a pointer, variable-length array, or fixed-size array
    if member_obj.pointer or member_obj.length or member_obj.fixedSizeArray:
        return True

    # Check if member is a bitmask or flags enum type
    if member_obj.limitType == 'bitmask':
        return True

    if hasattr(vk, 'bitmasks') and member_obj.type in vk.bitmasks:
        return True

    if hasattr(vk, 'flags') and member_obj.type in vk.flags:
        return True

    return False


def get_member_unsupported_default(vk: VulkanObject, struct_name: str, member_name: str) -> Any:
    """
    Queries VulkanObject to determine the default fallback value for an unsupported
    or unlisted member based on vk.xml metadata (limitType, member type, pointers/arrays).
    """
    # 1. Feature structure members systematically default to False
    if struct_name.endswith("Features"):
        return False

    struct_obj = vk.structs.get(struct_name) or getStructByName(vk.structs, struct_name)
    if not struct_obj:
        return False

    member_obj = getMemberByName(struct_obj, member_name)
    if not member_obj:
        return False

    is_bool = member_obj.type in ('VkBool32', 'bool')
    limit_type = getattr(member_obj, 'limitType', None)

    # 2. Boolean members (VkBool32 / bool)
    if is_bool:
        if limit_type == 'min':
            return True
        # Handles 'max', 'bitmask', 'bits', or unspecified limittype for bools
        return False

    # 3. Non-boolean members (Lists, Bitmasks, Numeric limits)
    if is_member_list_or_bitmask(vk, struct_name, member_name):
        return []

    if limit_type in ('max', 'min'):
        return 0

    return 0


def is_member_unsupported_default(vk: VulkanObject, struct_name: str, member_name: str, value: Any) -> bool:
    """Returns True if value is the default value of an unsupported struct_name::member_name capability."""
    return value == get_member_unsupported_default(vk, struct_name, member_name)


def parse_property_value(vk: VulkanObject, struct_name: str, prop_name: str, val_str: str) -> Any:
    if val_str is None or val_str == '???':
        return None
    val_str = val_str.strip()
    if val_str == 'true' or val_str == 'VK_TRUE':
        return True
    if val_str == 'false' or val_str == 'VK_FALSE':
        return False

    # Dynamically check if '0' or '' refers to an empty array/bitmask or a scalar zero
    if val_str == '0' or val_str == '':
        if is_member_list_or_bitmask(vk, struct_name, prop_name):
            return []
        if val_str == '':
            return ''
        return 0

    if '|' in val_str or val_str.startswith('VK_'):
        flags = [f.strip() for f in val_str.split('|') if f.strip()]
        return flags

    if ',' in val_str:
        parts = [p.strip() for p in val_str.split(',')]
        parsed_parts = []
        for p in parts:
            try:
                if '.' in p:
                    parsed_parts.append(float(p))
                else:
                    parsed_parts.append(int(p))
            except ValueError:
                parsed_parts.append(p)
        return parsed_parts

    try:
        if '.' in val_str:
            return float(val_str)
        return int(val_str)
    except ValueError:
        pass

    return val_str


def gatherSatisfiedCoreRequiredPropertiesForVersion(
    vk: VulkanObject, 
    exact_ver: VK_VERSION,
    api_version: VK_VERSION, 
    enabled_exts: set[str], 
    enabled_features: set[tuple[str, str]],
    ignore_unsupported: bool = False,
    skip_unsupported_defaults: bool = False
) -> dict[str, Any]:
    from source.profiles_json_utils import merge_capability_value
    satisfied_properties: dict[str, Any] = {}

    if exact_ver == VK_VERSION.NONE or api_version == VK_VERSION.NONE or exact_ver > api_version:
        return satisfied_properties

    ver_obj = vk.versions.get(exact_ver.value)
    if not ver_obj:
        return satisfied_properties

    for req in getattr(ver_obj, 'propertyRequirement', []) or []:
        # Skip requirements with None or '???' values (Implementation-dependent / driver-specified)
        if req.value is None or req.value == '???':
            continue

        if ignore_unsupported and req.depends and req.depends.startswith('!'):
            continue

        if evaluateFeatureDepends(vk, req.depends, api_version, enabled_exts, enabled_features):
            parsed_val = parse_property_value(vk, req.struct, req.name, req.value)
            if parsed_val is None:
                continue

            # A value equal to the unsupported default (e.g. false for a 'max' VkBool32 limit) expresses that the
            # capability is unsupported: it's not a requirement but a default value. It's skipped when unsupported
            # values are ignored, or when requested because the default values are populated separately.
            if (ignore_unsupported or skip_unsupported_defaults) and is_member_unsupported_default(vk, req.struct, req.name, parsed_val):
                continue

            if req.struct == 'VkPhysicalDeviceLimits':
                vk_props = satisfied_properties.setdefault('VkPhysicalDeviceProperties', {})
                limits = vk_props.setdefault('limits', {})
                if req.name in limits:
                    limits[req.name] = merge_capability_value(req.name, limits[req.name], parsed_val)
                else:
                    limits[req.name] = parsed_val
            elif req.struct == 'VkPhysicalDeviceSparseProperties':
                vk_props = satisfied_properties.setdefault('VkPhysicalDeviceProperties', {})
                sparse = vk_props.setdefault('sparseProperties', {})
                if req.name in sparse:
                    sparse[req.name] = merge_capability_value(req.name, sparse[req.name], parsed_val)
                else:
                    sparse[req.name] = parsed_val
            else:
                struct_dict = satisfied_properties.setdefault(req.struct, {})
                if req.name in struct_dict:
                    struct_dict[req.name] = merge_capability_value(req.name, struct_dict[req.name], parsed_val)
                else:
                    struct_dict[req.name] = parsed_val

    return satisfied_properties


def _gatherSatisfiedFormatRequirements(
    vk: VulkanObject,
    requirements: list,
    api_version: VK_VERSION,
    enabled_exts: set[str],
    enabled_features: set[tuple[str, str]]
) -> dict[str, Any]:
    """Returns the format requirements whose 'depends' condition is satisfied, as the 'formats' element of a profile."""
    satisfied_formats: dict[str, Any] = {}
    for req in requirements or []:
        if not evaluateFeatureDepends(vk, req.depends, api_version, enabled_exts, enabled_features):
            continue
        members = satisfied_formats.setdefault(req.format, {}).setdefault(req.struct, {})
        flags = members.setdefault(req.name, [])
        for flag in req.flags:
            if flag not in flags:
                flags.append(flag)
    return satisfied_formats


def gatherSatisfiedCoreRequiredFormatsForVersion(
    vk: VulkanObject,
    exact_ver: VK_VERSION,
    api_version: VK_VERSION,
    enabled_exts: set[str],
    enabled_features: set[tuple[str, str]]
) -> dict[str, Any]:
    """Returns the format features the Vulkan version exact_ver requires, for a device of api_version."""
    if exact_ver == VK_VERSION.NONE or api_version == VK_VERSION.NONE or exact_ver > api_version:
        return {}
    ver_obj = vk.versions.get(exact_ver.value)
    if not ver_obj:
        return {}
    return _gatherSatisfiedFormatRequirements(vk, getattr(ver_obj, 'formatRequirement', None), api_version, enabled_exts, enabled_features)


def gatherSatisfiedExtensionRequiredFormats(
    vk: VulkanObject,
    ext_name: str,
    api_version: VK_VERSION,
    enabled_exts: set[str],
    enabled_features: set[tuple[str, str]]
) -> dict[str, Any]:
    """Returns the format features the extension ext_name requires."""
    ext_obj = vk.extensions.get(ext_name)
    if not ext_obj:
        return {}
    return _gatherSatisfiedFormatRequirements(vk, getattr(ext_obj, 'formatRequirement', None), api_version, enabled_exts, enabled_features)


def gatherSatisfiedExtensionRequiredProperties(
    vk: VulkanObject, 
    ext_name: str, 
    api_version: VK_VERSION, 
    enabled_exts: set[str], 
    enabled_features: set[tuple[str, str]],
    ignore_unsupported: bool = False,
    skip_unsupported_defaults: bool = False
) -> dict[str, Any]:
    from source.profiles_json_utils import merge_capability_value
    satisfied_properties: dict[str, Any] = {}

    if ext_name not in vk.extensions:
        return satisfied_properties

    ext_obj = vk.extensions[ext_name]
    for req in getattr(ext_obj, 'propertyRequirement', []) or []:
        # Skip requirements with None or '???' values (Implementation-dependent / driver-specified)
        if req.value is None or req.value == '???':
            continue

        if ignore_unsupported and req.depends and req.depends.startswith('!'):
            continue

        if evaluateFeatureDepends(vk, req.depends, api_version, enabled_exts, enabled_features):
            parsed_val = parse_property_value(vk, req.struct, req.name, req.value)
            if parsed_val is None:
                continue

            # A value equal to the unsupported default (e.g. false for a 'max' VkBool32 limit) expresses that the
            # capability is unsupported: it's not a requirement but a default value. It's skipped when unsupported
            # values are ignored, or when requested because the default values are populated separately.
            if (ignore_unsupported or skip_unsupported_defaults) and is_member_unsupported_default(vk, req.struct, req.name, parsed_val):
                continue

            struct_dict = satisfied_properties.setdefault(req.struct, {})
            if req.name in struct_dict:
                struct_dict[req.name] = merge_capability_value(req.name, struct_dict[req.name], parsed_val)
            else:
                struct_dict[req.name] = parsed_val

    return satisfied_properties