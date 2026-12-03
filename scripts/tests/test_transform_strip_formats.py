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

import argparse
import json
from pathlib import Path
import sys
import unittest

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from vulkan_object import VulkanObject
from source.vulkan_object_utils import initVulkanObject
from source.transform_strip_duplication import strip_duplication_profiles_files


class TestConvertStripFormat(unittest.TestCase):
    registry_path = None

    def setUp(self):
        self.vk: VulkanObject = initVulkanObject('vulkan', self.registry_path)

    def test_strip_formats_duplication_vulkan11(self):
        """
        Verifies format feature list duplication stripping for a Vulkan 1.1 profile
        using VkFormatProperties. Duplicate list entries are stripped while unique entries remain.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v11_formats_profile": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v11_formats_profile": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT",
                                    "VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_formats_duplication_vulkan13(self):
        """
        Verifies format feature list duplication stripping for a Vulkan 1.3 profile
        using VkFormatProperties3. Completely identical format definitions across capability blocks are fully stripped.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v13_formats_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v13_formats_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_formats_duplication_mixed_properties(self):
        """
        Verifies format feature duplication stripping when a capability block contains
        both VkFormatProperties and VkFormatProperties3 for the same format. VkFormatProperties
        is merged into VkFormatProperties3, leaving only VkFormatProperties3 structures, and
        VkFormatProperties3 structures fully matched in parent blocks are stripped.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v13_mixed_formats_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"
                                ]
                            },
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"
                                ]
                            },
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_STORAGE_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_v13_mixed_formats_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_STORAGE_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_intra_block_format_alias_duplication(self):
        """
        Verifies that when a single capability block contains duplicate format property structure
        aliases (e.g., VkFormatProperties3 and VkFormatProperties3KHR), the extension alias structure
        is stripped in favor of the canonical core structure.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]
                            },
                            "VkFormatProperties3KHR": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_format_properties_aliases_keep_format_properties3(self):
        """
        Verifies that when a capability block defines a format with VkFormatProperties,
        VkFormatProperties2KHR, VkFormatProperties3 and VkFormatProperties3KHR, only VkFormatProperties3
        is kept, with the 32-bit format features converted and merged into it.
        VkFormatProperties4KHR is not an alias of the other structures so it is kept.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "extensions": {
                        "VK_KHR_extended_flags": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_TRANSFER_SRC_BIT"],
                                "bufferFeatures": ["VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT"]
                            },
                            "VkFormatProperties2KHR": {
                                "formatProperties": {
                                    "optimalTilingFeatures": ["VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT"]
                                }
                            },
                            "VkFormatProperties3": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]
                            },
                            "VkFormatProperties3KHR": {
                                "linearTilingFeatures": ["VK_FORMAT_FEATURE_2_STORAGE_READ_WITHOUT_FORMAT_BIT"]
                            },
                            "VkFormatProperties4KHR": {}
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "extensions": {
                        "VK_KHR_extended_flags": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_STORAGE_READ_WITHOUT_FORMAT_BIT",
                                    "VK_FORMAT_FEATURE_2_TRANSFER_SRC_BIT"
                                ],
                                "bufferFeatures": ["VK_FORMAT_FEATURE_2_VERTEX_BUFFER_BIT"],
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_2_COLOR_ATTACHMENT_BIT"]
                            },
                            "VkFormatProperties4KHR": {}
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_format_properties_aliases_keep_format_properties3khr(self):
        """
        Verifies that a Vulkan 1.2 profile defining a format with VkFormatProperties and
        VkFormatProperties3KHR only keeps VkFormatProperties3KHR, with the 32-bit format
        features converted and merged into it.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-131.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.2.131",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "extensions": {
                        "VK_KHR_format_feature_flags2": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"]
                            },
                            "VkFormatProperties3KHR": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-131.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.2.131",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "extensions": {
                        "VK_KHR_format_feature_flags2": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3KHR": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_2_BLIT_SRC_BIT"]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_format_properties_aliases_keep_format_properties(self):
        """
        Verifies that a Vulkan 1.1 profile defining a format with VkFormatProperties and
        VkFormatProperties2 only keeps VkFormatProperties, with the VkFormatProperties2
        format features merged into it.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-108.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.1.108",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                            },
                            "VkFormatProperties2": {
                                "formatProperties": {
                                    "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"],
                                    "bufferFeatures": ["VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT"]
                                }
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-108.json#",
            "profiles": {
                "VP_LUNARG_test": {
                    "version": 1,
                    "api-version": "1.1.108",
                    "capabilities": ["caps_format"]
                }
            },
            "capabilities": {
                "caps_format": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"],
                                "bufferFeatures": ["VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT"]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_strip_formats_duplication_extended_flags(self):
        """
        Verifies format feature list duplication stripping across capability blocks
        when declaring VK_KHR_extended_flags while using VkFormatProperties3 alongside
        an empty VkFormatProperties4KHR structure. Duplicate extension declarations,
        identical format feature flags, and redundant empty VkFormatProperties4KHR
        structures are stripped, preserving updated feature lists.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_TEST_extended_flags_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "extensions": {
                        "VK_KHR_extended_flags": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_COLOR_ATTACHMENT_BIT"
                                ]
                            },
                            "VkFormatProperties4KHR": {}
                        }
                    }
                },
                "caps2": {
                    "extensions": {
                        "VK_KHR_extended_flags": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_COLOR_ATTACHMENT_BIT",
                                    "VK_FORMAT_FEATURE_2_STORAGE_IMAGE_BIT"
                                ]
                            },
                            "VkFormatProperties4KHR": {}
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_TEST_extended_flags_profile": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": [
                        "caps1",
                        "caps2"
                    ]
                }
            },
            "capabilities": {
                "caps1": {
                    "extensions": {
                        "VK_KHR_extended_flags": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "linearTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"
                                ],
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_COLOR_ATTACHMENT_BIT"
                                ]
                            },
                            "VkFormatProperties4KHR": {}
                        }
                    }
                },
                "caps2": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties3": {
                                "optimalTilingFeatures": [
                                    "VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT",
                                    "VK_FORMAT_FEATURE_2_COLOR_ATTACHMENT_BIT",
                                    "VK_FORMAT_FEATURE_2_STORAGE_IMAGE_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        strip_duplication_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def strip_format_names(self, api_version: str, formats: dict, parent_formats: dict = None) -> dict:
        """
        Strips the duplication of a profile defining the formats and VK_EXT_4444_formats, requiring a parent profile
        defining parent_formats when given, and returns the stripped formats of the profile.
        """
        json_data = {
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-204.json#",
            "profiles": {
                "VP_TEST_child": {"version": 1, "api-version": api_version, "capabilities": ["caps_child"]}
            },
            "capabilities": {
                "caps_child": {"extensions": {"VK_EXT_4444_formats": 1}, "formats": formats}
            }
        }
        if parent_formats is not None:
            json_data["profiles"]["VP_TEST_parent"] = {"version": 1, "api-version": api_version, "capabilities": ["caps_parent"]}
            json_data["profiles"]["VP_TEST_child"]["profiles"] = ["VP_TEST_parent"]
            json_data["capabilities"]["caps_parent"] = {"extensions": {"VK_EXT_4444_formats": 1}, "formats": parent_formats}

        json_files_dict = {"test_profile.json": json_data}
        strip_duplication_profiles_files(self.vk, json_files_dict)
        return json_files_dict["test_profile.json"]["capabilities"]["caps_child"].get("formats", {})

    def test_strip_format_name_aliases_core_name(self):
        """
        Verifies that a format defined by its core name and by its extension name (VK_EXT_4444_formats, promoted to
        Vulkan 1.3) in a Vulkan 1.3 profile is merged into its core name, the format features of both names are kept.
        """
        formats = self.strip_format_names("1.3.0", {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            },
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"]}
            }
        })

        self.assertEqual(formats, {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"]}
            }
        })

    def test_strip_format_name_aliases_extension_name(self):
        """
        Verifies that a format defined by its core name and by its extension name in a Vulkan 1.2 profile, below the
        promotion of VK_EXT_4444_formats, is merged into its extension name.
        """
        formats = self.strip_format_names("1.2.0", {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            },
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {"linearTilingFeatures": ["VK_FORMAT_FEATURE_BLIT_SRC_BIT"]}
            }
        })

        self.assertEqual(formats, {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {
                    "linearTilingFeatures": ["VK_FORMAT_FEATURE_BLIT_SRC_BIT"],
                    "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                }
            }
        })

    def test_strip_format_name_aliases_single_name_kept(self):
        """
        Verifies that a format defined by a single name is kept with this name, even when it isn't the preferred name.
        """
        format_properties = {"VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}}
        formats = self.strip_format_names("1.3.0", {"VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": format_properties})

        self.assertEqual(formats, {"VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": format_properties})

    def test_strip_format_name_aliases_inherited(self):
        """
        Verifies that a format defined by a required profile with its core name is duplicated by the same format
        defined with its extension name: the duplicated format is removed, a different format is kept by core name.
        """
        parent_formats = {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            },
            "VK_FORMAT_A4B4G4R4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            }
        }

        # 1. The same format features by the other name are removed
        formats = self.strip_format_names("1.3.0", {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            },
            "VK_FORMAT_A4B4G4R4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}
            }
        }, parent_formats)
        self.assertEqual(formats, {})

        # 2. Different format features are kept, by the name the profile API version uses. As for the other lists,
        # a list of format features is only removed when it is a duplicate.
        formats = self.strip_format_names("1.3.0", {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16_EXT": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"]}
            }
        }, parent_formats)
        self.assertEqual(formats, {
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": {
                "VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_BLIT_SRC_BIT"]}
            }
        })


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestConvertStripFormat.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)