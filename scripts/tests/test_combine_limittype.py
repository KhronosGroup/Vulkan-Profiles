#!/usr/bin/python3
#
# Copyright (c) 2026-2026 Google, Inc.
# Copyright (C) 2026-2026 Valve Corporation
# Copyright (c) 2026-2026 LunarG, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License")
# xxxx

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
from source.generate_profiles_combine import VulkanProfilesCombineGenerator, CombineConfig


class TestCombineLimitType(unittest.TestCase):
    registry_path = None

    @classmethod
    def setUpClass(cls):
        cls.vk: VulkanObject = initVulkanObject('vulkan', cls.registry_path)

    def _run_combine(self, json_text_a: str, json_text_b: str, mode: str = "intersection") -> dict:
        json_a = json.loads(json_text_a)
        json_b = json.loads(json_text_b)

        p_config = CombineConfig.__new__(CombineConfig)
        p_config.name = "VP_TEST_combined"
        p_config.version = 1
        p_config.label = "Test combined profile"
        p_config.description = "Test profile"
        p_config.stage = "STABLE"
        p_config.api_version = ["1", "2", "0"]
        p_config.required_profiles = []
        p_config.input_jsons = [json_a, json_b]
        p_config.input_profile_names = ["VP_TEST_a", "VP_TEST_b"]
        p_config.input_profile_values = [json_a["profiles"]["VP_TEST_a"], json_b["profiles"]["VP_TEST_b"]]
        p_config.combine_mode = mode

        profile_file = {
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {},
            "profiles": {},
            "contributors": {},
            "history": []
        }

        combiner = VulkanProfilesCombineGenerator(self.vk)
        combiner.combine(p_config, profile_file, mode=mode)

        return profile_file

    def test_combine_limittype_max_and_bits(self):
        """
        Tests 'max' and 'bits' limit types (e.g. maxImageDimension2D, subPixelPrecisionBits).
        - Intersection mode selects min(A, B).
        - Union mode selects max(A, B).
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxImageDimension2D": 16384,
                                "subPixelPrecisionBits": 8
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxImageDimension2D": 8192,
                                "subPixelPrecisionBits": 4
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxImageDimension2D": 8192,
                                "subPixelPrecisionBits": 4
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxImageDimension2D": 16384,
                                "subPixelPrecisionBits": 8
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_max_array(self):
        """
        Tests multi-element fixed-size array 'max' limit types (e.g. maxComputeWorkGroupCount).
        - Intersection mode calculates element-wise min: min([65535, 4096, 4096], [4096, 65535, 2048]) -> [4096, 4096, 2048].
        - Union mode calculates element-wise max: max([65535, 4096, 4096], [4096, 65535, 2048]) -> [65535, 65535, 4096].
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxComputeWorkGroupCount": [65535, 4096, 4096]
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxComputeWorkGroupCount": [4096, 65535, 2048]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxComputeWorkGroupCount": [4096, 4096, 2048]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "maxComputeWorkGroupCount": [65535, 65535, 4096]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_min_pot(self):
        """
        Tests 'min,pot' compound limit types (e.g. minUniformBufferOffsetAlignment).
        - Intersection mode calculates max(A, B) if both are power-of-two.
        - Union mode calculates min(A, B) if both are power-of-two.
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "minUniformBufferOffsetAlignment": 64
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "minUniformBufferOffsetAlignment": 256
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "minUniformBufferOffsetAlignment": 256
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "minUniformBufferOffsetAlignment": 64
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_min_mul(self):
        """
        Tests 'min,mul' compound limit types (e.g. bufferImageGranularity).
        - Finding a value: Integer LCM (12 vs 16 -> 48) in intersection; GCD (12 vs 16 -> 4) in union.
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "bufferImageGranularity": 12
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "bufferImageGranularity": 16
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "bufferImageGranularity": 48
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "bufferImageGranularity": 4
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_min_mul_compatible_floats(self):
        """
        Tests 'min,mul' float limit types when values are integer multiples.
        - Intersection mode selects 5.0 for (2.5, 5.0).
        - Union mode selects 2.5 for (2.5, 5.0).
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeGranularity": 2.5
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeGranularity": 5.0
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeGranularity": 5.0
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeGranularity": 2.5
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_host_image_copy_properties(self):
        """
        Tests combining of VkPhysicalDeviceHostImageCopyProperties (pCopySrcLayouts and pCopyDstLayouts).
        - Intersection mode calculates list intersection of VkImageLayout enum strings.
        - Synchronizes copySrcLayoutCount and copyDstLayoutCount to match list lengths.
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceHostImageCopyProperties": {
                            "copySrcLayoutCount": 2,
                            "copyDstLayoutCount": 2,
                            "pCopySrcLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL",
                                "VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL"
                            ],
                            "pCopyDstLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL",
                                "VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL"
                            ]
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.3.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceHostImageCopyProperties": {
                            "copySrcLayoutCount": 2,
                            "copyDstLayoutCount": 2,
                            "pCopySrcLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL",
                                "VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL"
                            ],
                            "pCopyDstLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL",
                                "VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL"
                            ]
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceHostImageCopyProperties": {
                            "copySrcLayoutCount": 1,
                            "copyDstLayoutCount": 2,
                            "pCopySrcLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL"
                            ],
                            "pCopyDstLayouts": [
                                "VK_IMAGE_LAYOUT_GENERAL",
                                "VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL"
                            ]
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

    def test_combine_limittype_bitmask(self):
        """
        Tests 'bitmask' flag bit arrays (e.g. sampledImageColorSampleCounts).
        - Intersection mode takes common flags (set intersection).
        - Union mode takes all unique flags (set union).
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": [
                                    "VK_SAMPLE_COUNT_1_BIT",
                                    "VK_SAMPLE_COUNT_2_BIT",
                                    "VK_SAMPLE_COUNT_4_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": [
                                    "VK_SAMPLE_COUNT_1_BIT",
                                    "VK_SAMPLE_COUNT_4_BIT",
                                    "VK_SAMPLE_COUNT_8_BIT"
                                ]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": [
                                    "VK_SAMPLE_COUNT_1_BIT",
                                    "VK_SAMPLE_COUNT_4_BIT"
                                ]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": [
                                    "VK_SAMPLE_COUNT_1_BIT",
                                    "VK_SAMPLE_COUNT_2_BIT",
                                    "VK_SAMPLE_COUNT_4_BIT",
                                    "VK_SAMPLE_COUNT_8_BIT"
                                ]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_bitmask_int(self):
        """
        Tests integer 'bitmask' limit types (e.g. integer bitwise sample count masks).
        - Intersection mode calculates bitwise AND (1 & 3 = 1).
        - Union mode calculates bitwise OR (1 | 3 = 3).
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": 1
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": 3
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": 1
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "sampledImageColorSampleCounts": 3
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_range(self):
        """
        Tests 'range' limit arrays [min, max] (e.g. pointSizeRange, lineWidthRange).
        - Intersection mode takes [max(A.min, B.min), min(A.max, B.max)].
        - Union mode takes [min(A.min, B.min), max(A.max, B.max)].
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeRange": [1.0, 64.0]
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeRange": [2.0, 128.0]
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeRange": [2.0, 64.0]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        expected_json_union = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "pointSizeRange": [1.0, 128.0]
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

        combined_union = self._run_combine(input_json_a, input_json_b, mode="union")
        expected_union = json.loads(expected_json_union)
        self.assertEqual(combined_union, expected_union)

    def test_combine_limittype_exact_and_noauto(self):
        """
        Tests 'exact' and 'noauto' limit types.
        - 'exact' limits (e.g. pointClippingBehavior in PointClippingProperties):
          preserved if values match, and dropped if they differ.
        - 'noauto' limits (e.g. vendorID/deviceID in Properties or driverID in DriverProperties) are unmergeable metadata and always excluded.
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "vendorID": 4098,
                            "deviceID": 26880,
                            "limits": {
                                "timestampComputeAndGraphics": true
                            }
                        },
                        "VkPhysicalDeviceDriverProperties": {
                            "driverID": "VK_DRIVER_ID_NVIDIA_PROPRIETARY"
                        },
                        "VkPhysicalDevicePointClippingProperties": {
                            "pointClippingBehavior": "VK_POINT_CLIPPING_BEHAVIOR_ALL_CLIP_PLANES"
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "vendorID": 4098,
                            "deviceID": 26881,
                            "limits": {
                                "timestampComputeAndGraphics": true
                            }
                        },
                        "VkPhysicalDeviceDriverProperties": {
                            "driverID": "VK_DRIVER_ID_AMD_PROPRIETARY"
                        },
                        "VkPhysicalDevicePointClippingProperties": {
                            "pointClippingBehavior": "VK_POINT_CLIPPING_BEHAVIOR_USER_CLIP_PLANES_ONLY"
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "limits": {
                                "timestampComputeAndGraphics": true
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

    def test_combine_limittype_struct(self):
        """
        Tests 'struct' limit types (e.g. VkPhysicalDeviceProperties::limits and VkPhysicalDeviceProperties::sparseProperties).
        Verifies recursive sub-structure parsing and member limit evaluations.
        """
        input_json_a = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_a": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_a"]
                }
            },
            "capabilities": {
                "cap_a": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "sparseProperties": {
                                "residencyStandard2DBlockShape": true,
                                "residencyAlignedMipSize": true
                            }
                        }
                    }
                }
            }
        }"""

        input_json_b = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                "VP_TEST_b": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "capabilities": ["cap_b"]
                }
            },
            "capabilities": {
                "cap_b": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "sparseProperties": {
                                "residencyStandard2DBlockShape": false,
                                "residencyAlignedMipSize": true
                            }
                        }
                    }
                }
            }
        }"""

        expected_json_intersection = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "capabilities": {
                "VP_TEST_combined_block": {
                    "properties": {
                        "VkPhysicalDeviceProperties": {
                            "sparseProperties": {
                                "residencyAlignedMipSize": true,
                                "residencyStandard2DBlockShape": false
                            }
                        }
                    }
                }
            },
            "profiles": {
                "VP_TEST_combined": {
                    "version": 1,
                    "api-version": "1.2.0",
                    "label": "Test combined profile",
                    "description": "Test profile",
                    "capabilities": ["VP_TEST_combined_block"]
                }
            },
            "contributors": {},
            "history": []
        }"""

        combined_intersection = self._run_combine(input_json_a, input_json_b, mode="intersection")
        expected_intersection = json.loads(expected_json_intersection)
        self.assertEqual(combined_intersection, expected_intersection)

    def _limits_profile_json(self, profile_name: str, limits: dict) -> str:
        return json.dumps({
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
            "profiles": {
                profile_name: {"version": 1, "api-version": "1.2.0", "capabilities": ["cap"]}
            },
            "capabilities": {
                "cap": {"properties": {"VkPhysicalDeviceProperties": {"limits": limits}}}
            }
        })

    def _combined_limits(self, limits_a: dict, limits_b: dict, mode: str) -> dict:
        combined = self._run_combine(
            self._limits_profile_json("VP_TEST_a", limits_a), self._limits_profile_json("VP_TEST_b", limits_b), mode=mode
        )
        block = combined["capabilities"].get("VP_TEST_combined_block", {})
        return block.get("properties", {}).get("VkPhysicalDeviceProperties", {}).get("limits", {})

    def test_combine_limittype_mismatch_core_minimum(self):
        """
        Tests values which can't be combined following their limittype, e.g. 'min,pot' values which aren't powers
        of two: with intersection and union, the Vulkan core requirement of the combined profile Vulkan version is
        used instead of removing the member (minUniformBufferOffsetAlignment: 256 for Vulkan 1.0), unless a profile
        value is less capable than the Vulkan core requirement. A member without a Vulkan core requirement
        (optimalBufferCopyOffsetAlignment) is still removed.
        """
        for mode in ("intersection", "union"):
            with self.subTest(mode=mode):
                limits = self._combined_limits(
                    {"minUniformBufferOffsetAlignment": 96, "optimalBufferCopyOffsetAlignment": 96, "maxImageDimension2D": 8192},
                    {"minUniformBufferOffsetAlignment": 64, "optimalBufferCopyOffsetAlignment": 64, "maxImageDimension2D": 8192},
                    mode
                )
                self.assertEqual(limits, {"minUniformBufferOffsetAlignment": 256, "maxImageDimension2D": 8192})

                # 384 is less capable than the Vulkan core requirement of 256
                limits = self._combined_limits(
                    {"minUniformBufferOffsetAlignment": 384}, {"minUniformBufferOffsetAlignment": 64}, mode
                )
                self.assertEqual(limits, {"minUniformBufferOffsetAlignment": 384})

    def test_combine_limittype_mismatch_core_minimum_float(self):
        """
        Tests 'min,mul' float values without a common multiple: the Vulkan core requirement for the features
        required by the combined profile is used (lineWidthGranularity: 1.0 when wideLines is supported).
        """
        def profile_json(profile_name: str, granularity: float) -> str:
            return json.dumps({
                "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
                "profiles": {
                    profile_name: {"version": 1, "api-version": "1.2.0", "capabilities": ["cap"]}
                },
                "capabilities": {
                    "cap": {
                        "features": {"VkPhysicalDeviceFeatures": {"wideLines": True}},
                        "properties": {"VkPhysicalDeviceProperties": {"limits": {"lineWidthGranularity": granularity}}}
                    }
                }
            })

        for mode in ("intersection", "union"):
            with self.subTest(mode=mode):
                combined = self._run_combine(profile_json("VP_TEST_a", 0.3), profile_json("VP_TEST_b", 0.125), mode=mode)
                limits = combined["capabilities"]["VP_TEST_combined_block"]["properties"]["VkPhysicalDeviceProperties"]["limits"]
                self.assertEqual(limits, {"lineWidthGranularity": 1.0})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestCombineLimitType.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)
    