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
from source.transform_utils import PullBits
from source.transform_pull_aliases import pull_aliases_profiles_files


class TestConvertPullAliases(unittest.TestCase):
    registry_path = None

    def setUp(self):
        self.vk: VulkanObject = initVulkanObject('vulkan', self.registry_path)

    def test_pull_structural_feature_aliases_vulkan_10(self):
        """
        Verifies that expanding feature aliases in a Vulkan 1.0 profile populates 
        structural aliases (e.g. VkPhysicalDeviceVariablePointerFeaturesKHR and 
        VkPhysicalDeviceVariablePointersFeaturesKHR) only when the defining extension is enabled.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceVariablePointerFeaturesKHR": {
                            "variablePointersStorageBuffer": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceVariablePointerFeaturesKHR": {
                            "variablePointersStorageBuffer": true
                        },
                        "VkPhysicalDeviceVariablePointersFeaturesKHR": {
                            "variablePointersStorageBuffer": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_structural_feature_aliases_vulkan_11(self):
        """
        Verifies that expanding feature aliases in a Vulkan 1.1 profile populates 
        Core 1.1 split structures and extension aliases for enabled extensions,
        but NOT VkPhysicalDeviceVulkan11Features (which requires Vulkan 1.2+).
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_v11": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_16bit_storage": 1,
                        "VK_KHR_multiview": 1
                    },
                    "features": {
                        "VkPhysicalDevice16BitStorageFeatures": {
                            "storageBuffer16BitAccess": true
                        },
                        "VkPhysicalDeviceMultiviewFeaturesKHR": {
                            "multiview": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_v11": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_16bit_storage": 1,
                        "VK_KHR_multiview": 1
                    },
                    "features": {
                        "VkPhysicalDevice16BitStorageFeatures": {
                            "storageBuffer16BitAccess": true
                        },
                        "VkPhysicalDevice16BitStorageFeaturesKHR": {
                            "storageBuffer16BitAccess": true
                        },
                        "VkPhysicalDeviceMultiviewFeatures": {
                            "multiview": true
                        },
                        "VkPhysicalDeviceMultiviewFeaturesKHR": {
                            "multiview": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_structural_feature_aliases_vulkan_12(self):
        """
        Verifies that expanding feature aliases in a Vulkan 1.2 profile populates 
        Core 1.2 bundle structures (VkPhysicalDeviceVulkan12Features) and Core 1.2 split structures.
        Extension KHR aliases are populated only when the corresponding extension is enabled.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_v12": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_8bit_storage": 1
                    },
                    "features": {
                        "VkPhysicalDevice8BitStorageFeaturesKHR": {
                            "storageBuffer8BitAccess": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_v12": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_8bit_storage": 1
                    },
                    "features": {
                        "VkPhysicalDevice8BitStorageFeatures": {
                            "storageBuffer8BitAccess": true
                        },
                        "VkPhysicalDevice8BitStorageFeaturesKHR": {
                            "storageBuffer8BitAccess": true
                        },
                        "VkPhysicalDeviceVulkan12Features": {
                            "storageBuffer8BitAccess": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_structural_feature_aliases_profile_inheritance_vulkan11_to_vulkan12(self):
        """
        Verifies alias expansion across profile inheritance where parent Profile A is Vulkan 1.1
        and child Profile B is Vulkan 1.2.
        - Profile A (V1.1) block_a populates V1.1 core split structures and KHR extension aliases
          for enabled extensions (VK_KHR_16bit_storage, VK_KHR_multiview).
        - Profile B (V1.2) block_b inherits Profile A's capabilities and populates V1.2 bundle structures
          (VkPhysicalDeviceVulkan11Features, VkPhysicalDeviceVulkan11Properties, and
          VkPhysicalDeviceVulkan12Features) alongside core split structures. KHR extension structures
          are generated only for extensions present in inherited or local extension scope.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_a": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["block_a"]
                },
                "VP_TEST_profile_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "profiles": ["VP_TEST_profile_a"],
                    "capabilities": ["block_b"]
                }
            },
            "capabilities": {
                "block_a": {
                    "extensions": {
                        "VK_KHR_multiview": 1
                    },
                    "features": {
                        "VkPhysicalDevice16BitStorageFeatures": {
                            "storageBuffer16BitAccess": true
                        },
                        "VkPhysicalDeviceMultiviewFeaturesKHR": {
                            "multiview": true
                        }
                    },
                    "properties": {
                        "VkPhysicalDeviceMultiviewPropertiesKHR": {
                            "maxMultiviewViewCount": 6
                        }
                    }
                },
                "block_b": {
                    "extensions": {
                        "VK_KHR_8bit_storage": 1
                    },
                    "features": {
                        "VkPhysicalDevice8BitStorageFeaturesKHR": {
                            "storageBuffer8BitAccess": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_a": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["block_a"]
                },
                "VP_TEST_profile_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "profiles": ["VP_TEST_profile_a"],
                    "capabilities": ["VP_TEST_profile_a_to_vulkan12", "block_b"]
                }
            },
            "capabilities": {
                "VP_TEST_profile_a_to_vulkan12": {
                    "features": {
                        "VkPhysicalDeviceVulkan11Features": {
                            "storageBuffer16BitAccess": true,
                            "multiview": true
                        }
                    },
                    "properties": {
                        "VkPhysicalDeviceVulkan11Properties": {
                            "maxMultiviewViewCount": 6
                        }
                    }
                },
                "block_a": {
                    "extensions": {
                        "VK_KHR_multiview": 1
                    },
                    "features": {
                        "VkPhysicalDevice16BitStorageFeatures": {
                            "storageBuffer16BitAccess": true
                        },
                        "VkPhysicalDeviceMultiviewFeaturesKHR": {
                            "multiview": true
                        },
                        "VkPhysicalDeviceMultiviewFeatures": {
                            "multiview": true
                        }
                    },
                    "properties": {
                        "VkPhysicalDeviceMultiviewPropertiesKHR": {
                            "maxMultiviewViewCount": 6
                        },
                        "VkPhysicalDeviceMultiviewProperties": {
                            "maxMultiviewViewCount": 6
                        }
                    }
                },
                "block_b": {
                    "extensions": {
                        "VK_KHR_8bit_storage": 1
                    },
                    "features": {
                        "VkPhysicalDevice8BitStorageFeaturesKHR": {
                            "storageBuffer8BitAccess": true
                        },
                        "VkPhysicalDeviceVulkan12Features": {
                            "storageBuffer8BitAccess": true
                        },
                        "VkPhysicalDevice8BitStorageFeatures": {
                            "storageBuffer8BitAccess": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_aliases_core_and_extension_features(self):
        """
        Verifies that expanding feature aliases in a single Vulkan 1.1 profile block
        populates core split structures and extension aliases ONLY for enabled extensions.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_combined_aliases": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_shader_draw_parameters": 1,
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceShaderDrawParameterFeatures": {
                            "shaderDrawParameters": true
                        },
                        "VkPhysicalDeviceVariablePointerFeatures": {
                            "variablePointersStorageBuffer": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile_combined_aliases": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_shader_draw_parameters": 1,
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceShaderDrawParameterFeatures": {
                            "shaderDrawParameters": true
                        },
                        "VkPhysicalDeviceShaderDrawParametersFeatures": {
                            "shaderDrawParameters": true
                        },
                        "VkPhysicalDeviceVariablePointerFeatures": {
                            "variablePointersStorageBuffer": true
                        },
                        "VkPhysicalDeviceVariablePointerFeaturesKHR": {
                            "variablePointersStorageBuffer": true
                        },
                        "VkPhysicalDeviceVariablePointersFeatures": {
                            "variablePointersStorageBuffer": true
                        },
                        "VkPhysicalDeviceVariablePointersFeaturesKHR": {
                            "variablePointersStorageBuffer": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_line_rasterization_khr_not_included_when_khr_extension_not_enabled(self):
        """
        Verifies that when VK_EXT_line_rasterization is enabled in a Vulkan 1.3 profile,
        alias expansion populates VkPhysicalDeviceLineRasterizationFeaturesEXT,
        but does NOT populate VkPhysicalDeviceLineRasterizationFeaturesKHR because 
        VK_KHR_line_rasterization is not declared in the profile's extensions.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-273.json#",
            "profiles": {
                "VP_ANDROID_15_requirements": {
                    "version": 2,
                    "api-version": "1.3.273",
                    "capabilities": ["swBresenhamLines"]
                }
            },
            "capabilities": {
                "swBresenhamLines": {
                    "extensions": {
                        "VK_EXT_line_rasterization": 1
                    },
                    "features": {
                        "VkPhysicalDeviceLineRasterizationFeaturesEXT": {
                            "bresenhamLines": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-273.json#",
            "profiles": {
                "VP_ANDROID_15_requirements": {
                    "version": 2,
                    "api-version": "1.3.273",
                    "capabilities": ["swBresenhamLines"]
                }
            },
            "capabilities": {
                "swBresenhamLines": {
                    "extensions": {
                        "VK_EXT_line_rasterization": 1
                    },
                    "features": {
                        "VkPhysicalDeviceLineRasterizationFeaturesEXT": {
                            "bresenhamLines": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_aliases_unenabled_vendor_extension_features_not_included(self):
        """
        Verifies that expanding feature aliases in a profile with enabled KHR/EXT 
        extensions (VK_KHR_compute_shader_derivatives, VK_EXT_mutable_descriptor_type) 
        does NOT populate vendor extension feature structure aliases 
        (VkPhysicalDeviceComputeShaderDerivativesFeaturesNV, VkPhysicalDeviceMutableDescriptorTypeFeaturesVALVE)
        when those vendor extensions are not declared.
        """

        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-335.json#",
            "profiles": {
                "VP_ANDROID_18_requirements": {
                    "version": 3,
                    "api-version": "1.4.335",
                    "capabilities": ["MUST"]
                }
            },
            "capabilities": {
                "MUST": {
                    "extensions": {
                        "VK_KHR_compute_shader_derivatives": 1,
                        "VK_EXT_mutable_descriptor_type": 1
                    },
                    "features": {
                        "VkPhysicalDeviceComputeShaderDerivativesFeaturesKHR": {
                            "computeDerivativeGroupLinear": true
                        },
                        "VkPhysicalDeviceMutableDescriptorTypeFeaturesEXT": {
                            "mutableDescriptorType": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-335.json#",
            "profiles": {
                "VP_ANDROID_18_requirements": {
                    "version": 3,
                    "api-version": "1.4.335",
                    "capabilities": ["MUST"]
                }
            },
            "capabilities": {
                "MUST": {
                    "extensions": {
                        "VK_KHR_compute_shader_derivatives": 1,
                        "VK_EXT_mutable_descriptor_type": 1
                    },
                    "features": {
                        "VkPhysicalDeviceComputeShaderDerivativesFeaturesKHR": {
                            "computeDerivativeGroupLinear": true
                        },
                        "VkPhysicalDeviceMutableDescriptorTypeFeaturesEXT": {
                            "mutableDescriptorType": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_aliases_does_not_pull_dependent_limits_large_points(self):
        """
        Verifies that expanding feature aliases via pull-aliases does NOT
        populate dependent limits like pointSizeRange when largePoints is true.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "features": {
                        "VkPhysicalDeviceFeatures": {
                            "largePoints": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "features": {
                        "VkPhysicalDeviceFeatures": {
                            "largePoints": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))

    def test_pull_aliases_merges_subgroup_properties_across_aliased_structs(self):
        """
        Verifies that expanding property aliases across VkPhysicalDeviceSubgroupProperties and
        VkPhysicalDeviceVulkan11Properties merges array values (supportedStages/subgroupSupportedStages)
        rather than overwriting them with partial values.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-303.json#",
            "profiles": {
                "VP_TEST_profile_subgroup": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "properties": {
                        "VkPhysicalDeviceSubgroupProperties": {
                            "supportedStages": ["VK_SHADER_STAGE_COMPUTE_BIT", "VK_SHADER_STAGE_FRAGMENT_BIT"]
                        },
                        "VkPhysicalDeviceVulkan11Properties": {
                            "subgroupSupportedStages": ["VK_SHADER_STAGE_FRAGMENT_BIT"]
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.2-303.json#",
            "profiles": {
                "VP_TEST_profile_subgroup": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "properties": {
                        "VkPhysicalDeviceSubgroupProperties": {
                            "supportedStages": ["VK_SHADER_STAGE_COMPUTE_BIT", "VK_SHADER_STAGE_FRAGMENT_BIT"]
                        },
                        "VkPhysicalDeviceVulkan11Properties": {
                            "subgroupSupportedStages": ["VK_SHADER_STAGE_COMPUTE_BIT", "VK_SHADER_STAGE_FRAGMENT_BIT"]
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], json.loads(expected_json_text))


    def test_pull_inherited_aliases_with_profile_defined_aliases(self):
        """
        Verifies that pulling the aliases of the capabilities inherited from a lower Vulkan version
        required profile pulls all the supported inherited aliases into the transition block, including
        the aliases also defined by the profile which are combined with them (e.g. the inherited
        VkPhysicalDeviceSubgroupProperties::supportedStages COMPUTE and the profile
        VkPhysicalDeviceVulkan11Properties::subgroupSupportedStages FRAGMENT), and doesn't pull
        unsupported default values (e.g. multiviewGeometryShader = false).
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-131.json#",
            "profiles": {
                "VP_TEST_profile_a": {
                    "version": 1,
                    "api-version": "1.1.0",
                    "capabilities": ["block_a"]
                },
                "VP_TEST_profile_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "profiles": ["VP_TEST_profile_a"],
                    "capabilities": ["block_b"]
                },
                "VP_TEST_profile_c": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "profiles": ["VP_TEST_profile_a"],
                    "capabilities": ["block_c"]
                }
            },
            "capabilities": {
                "block_a": {
                    "features": {
                        "VkPhysicalDeviceMultiviewFeatures": {
                            "multiview": true,
                            "multiviewGeometryShader": false
                        },
                        "VkPhysicalDevice16BitStorageFeatures": {
                            "storageBuffer16BitAccess": true
                        }
                    },
                    "properties": {
                        "VkPhysicalDeviceSubgroupProperties": {
                            "supportedStages": [ "VK_SHADER_STAGE_COMPUTE_BIT" ]
                        }
                    }
                },
                "block_b": {
                    "features": {
                        "VkPhysicalDeviceVulkan11Features": {
                            "multiview": true
                        }
                    },
                    "properties": {
                        "VkPhysicalDeviceVulkan11Properties": {
                            "subgroupSupportedStages": [ "VK_SHADER_STAGE_FRAGMENT_BIT" ]
                        }
                    }
                },
                "block_c": {
                    "features": {
                        "VkPhysicalDeviceVulkan11Features": {
                            "multiview": true,
                            "storageBuffer16BitAccess": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        data = json_files_dict["test_profile.json"]
        capabilities = data["capabilities"]

        # 1. All the supported inherited aliases MUST be pulled into the transition block, including the ones
        # also defined by the profile, while the unsupported default values MUST NOT be pulled
        expected_transition_block = {
            "features": {"VkPhysicalDeviceVulkan11Features": {"multiview": True, "storageBuffer16BitAccess": True}},
            "properties": {"VkPhysicalDeviceVulkan11Properties": {"subgroupSupportedStages": ["VK_SHADER_STAGE_COMPUTE_BIT"]}}
        }
        self.assertEqual(data["profiles"]["VP_TEST_profile_b"]["capabilities"], ["VP_TEST_profile_a_to_vulkan12", "block_b"])
        self.assertEqual(capabilities["VP_TEST_profile_a_to_vulkan12"], expected_transition_block)

        # 2. The profile values MUST be kept in the profile capability block, to be combined with the transition block
        self.assertEqual(
            capabilities["block_b"]["properties"]["VkPhysicalDeviceVulkan11Properties"]["subgroupSupportedStages"],
            ["VK_SHADER_STAGE_FRAGMENT_BIT"]
        )

        # 3. The transition block MUST be added even when every supported inherited alias is defined by the profile
        self.assertEqual(data["profiles"]["VP_TEST_profile_c"]["capabilities"], ["VP_TEST_profile_a_to_vulkan12", "block_c"])

    def test_pull_inherited_aliases_formats(self):
        """
        Verifies that pulling the aliases of the formats inherited from a lower Vulkan version required profile
        pulls their VkFormatProperties3 format features into the transition block of a Vulkan 1.3 profile, merging
        the formats of the required profiles, while a profile with the same Vulkan version gets no transition block.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_profile_a": {
                    "version": 1,
                    "api-version": "1.0.0",
                    "capabilities": ["block_a"]
                },
                "VP_TEST_profile_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "profiles": ["VP_TEST_profile_a"],
                    "capabilities": ["block_b"]
                },
                "VP_TEST_profile_c": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "profiles": ["VP_TEST_profile_b"],
                    "capabilities": ["block_c"]
                },
                "VP_TEST_profile_d": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "profiles": ["VP_TEST_profile_c"],
                    "capabilities": ["block_d"]
                }
            },
            "capabilities": {
                "block_a": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "linearTilingFeatures": [],
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                            }
                        }
                    }
                },
                "block_b": {
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties": {
                                "optimalTilingFeatures": ["VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT"]
                            }
                        },
                        "VK_FORMAT_R8_UNORM": {
                            "VkFormatProperties": {
                                "bufferFeatures": ["VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT"]
                            }
                        }
                    }
                },
                "block_c": {
                    "features": {
                        "VkPhysicalDeviceVulkan13Features": {
                            "dynamicRendering": true
                        }
                    }
                },
                "block_d": {
                    "features": {
                        "VkPhysicalDeviceVulkan13Features": {
                            "synchronization2": true
                        }
                    }
                }
            }
        }"""

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        data = json_files_dict["test_profile.json"]
        capabilities = data["capabilities"]

        # 1. The Vulkan 1.2 profile MUST NOT get a transition block: the VkFormatProperties structure exists with Vulkan 1.0
        self.assertEqual(data["profiles"]["VP_TEST_profile_b"]["capabilities"], ["block_b"])
        self.assertNotIn("VkFormatProperties3", capabilities["block_b"]["formats"]["VK_FORMAT_R8G8B8A8_UNORM"])

        # 2. The Vulkan 1.3 profile transition block MUST express the format features of all the required profiles
        # with VkFormatProperties3, without the members without format features
        expected_transition_block = {
            "formats": {
                "VK_FORMAT_R8G8B8A8_UNORM": {
                    "VkFormatProperties3": {
                        "optimalTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT", "VK_FORMAT_FEATURE_2_STORAGE_IMAGE_BIT"]
                    }
                },
                "VK_FORMAT_R8_UNORM": {
                    "VkFormatProperties3": {
                        "bufferFeatures": ["VK_FORMAT_FEATURE_2_VERTEX_BUFFER_BIT"]
                    }
                }
            }
        }
        self.assertEqual(data["profiles"]["VP_TEST_profile_c"]["capabilities"], ["VP_TEST_profile_b_to_vulkan13", "block_c"])
        transition_block = capabilities["VP_TEST_profile_b_to_vulkan13"]
        transition_block["formats"]["VK_FORMAT_R8G8B8A8_UNORM"]["VkFormatProperties3"]["optimalTilingFeatures"].sort()
        self.assertEqual(transition_block, expected_transition_block)

        # 3. VkFormatProperties3KHR MUST NOT be pulled: the transition block declares no extension
        for structs in transition_block["formats"].values():
            self.assertNotIn("VkFormatProperties3KHR", structs)

        # 4. The Vulkan 1.3 profile requiring a Vulkan 1.3 profile MUST NOT get a transition block
        self.assertEqual(data["profiles"]["VP_TEST_profile_d"]["capabilities"], ["block_d"])

    def test_pull_aliases_format_properties2_pnext_chain(self):
        """
        Verifies that pulling aliases expands the VkFormatProperties2 format features to the VkFormatProperties[3]
        structures, and keeps the other VkFormatProperties2 pNext chain structures as they are.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.3.204",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_EXT_image_drm_format_modifier": 1,
                        "VK_EXT_multisampled_render_to_single_sampled": 1,
                        "VK_ARM_tensors": 1
                    },
                    "formats": {
                        "VK_FORMAT_R8G8B8A8_UNORM": {
                            "VkFormatProperties2": {
                                "formatProperties": {
                                    "optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                                }
                            },
                            "VkSubpassResolvePerformanceQueryEXT": {
                                "optimal": true
                            },
                            "VkTensorFormatPropertiesARM": {
                                "optimalTilingTensorFeatures": ["VK_FORMAT_FEATURE_2_TENSOR_SHADER_BIT_ARM"]
                            },
                            "VkDrmFormatModifierPropertiesListEXT": {
                                "drmFormatModifierCount": 1,
                                "pDrmFormatModifierProperties": [
                                    {
                                        "drmFormatModifier": 0,
                                        "drmFormatModifierPlaneCount": 1,
                                        "drmFormatModifierTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                                    }
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        original_formats = json.loads(original_json_text)["capabilities"]["baseline"]["formats"]["VK_FORMAT_R8G8B8A8_UNORM"]

        json_files_dict = {"test_profile.json": json.loads(original_json_text)}
        pull_aliases_profiles_files(self.vk, [PullBits.ALIASES], json_files_dict)

        formats = json_files_dict["test_profile.json"]["capabilities"]["baseline"]["formats"]["VK_FORMAT_R8G8B8A8_UNORM"]

        # 1. The VkFormatProperties2 format features MUST be expanded to VkFormatProperties and VkFormatProperties3, without the formatProperties wrapper
        self.assertNotIn("VkFormatProperties2", formats)
        self.assertEqual(formats["VkFormatProperties"], {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]})
        self.assertEqual(formats["VkFormatProperties3"], {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_2_SAMPLED_IMAGE_BIT"]})

        # 2. The other VkFormatProperties2 pNext chain structures MUST be kept as they are
        for struct_name in ["VkSubpassResolvePerformanceQueryEXT", "VkTensorFormatPropertiesARM", "VkDrmFormatModifierPropertiesListEXT"]:
            self.assertEqual(formats[struct_name], original_formats[struct_name])

        # 3. Their members MUST NOT be added to the format features structures
        self.assertNotIn("optimalTilingTensorFeatures", formats["VkFormatProperties3"])
        self.assertNotIn("optimal", formats["VkFormatProperties"])

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestConvertPullAliases.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)