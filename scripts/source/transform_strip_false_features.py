#!/usr/bin/python3
#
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

"""
Removes the features set to false from the capability blocks.

A feature set to false in a profile is not a requirement: the profile doesn't require the feature, a device supporting
it still supports the profile. The Profiles layer uses these values to set the features the device reports to false,
but the Vulkan Profiles API library compares each feature with the profile value, so a feature set to false would
reject the devices supporting it.
"""

from source.vulkan_object_utils import VulkanObject


def _strip_false_members(members: dict):
    """Removes the members set to false, recursively for the nested structures, and the structures left empty."""
    for member_name in list(members.keys()):
        value = members[member_name]
        if isinstance(value, dict):
            _strip_false_members(value)
            if not value:
                del members[member_name]
        elif value is False:
            del members[member_name]


def strip_false_features_capabilities_block(block: dict):
    """Removes the features set to false of a capability block, and the feature structures left empty."""
    features = block.get("features")
    if not isinstance(features, dict):
        return
    _strip_false_members(features)
    if not features:
        del block["features"]


def strip_false_features_profiles_files(vk: VulkanObject, json_files_dict: dict):
    """Removes the features set to false from all the capability blocks of the profiles files."""
    for file_data in json_files_dict.values():
        if not isinstance(file_data, dict):
            continue
        for block in file_data.get("capabilities", {}).values():
            if isinstance(block, dict):
                strip_false_features_capabilities_block(block)
