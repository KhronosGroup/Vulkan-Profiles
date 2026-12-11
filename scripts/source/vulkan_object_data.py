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

from dataclasses import dataclass
import vulkan_object

try:
    from vulkan_object import PropertyRequirement
except ImportError:
    @dataclass
    class PropertyRequirement:
        """Fallback dataclass when PropertyRequirement is absent in external vulkan_object.py."""
        struct: str # The name of the struct containing the properties.
        name: str # The name of the property within the struct.
        value: (str | None) = None # When set to None, the property is considered implementation-dependent and not required.
        depends: (str | None) = None # When set to None, the property is considered unconditional. Otherwise, it is conditional on the specified feature being enabled.

    vulkan_object.PropertyRequirement = PropertyRequirement

try:
    from vulkan_object import FormatRequirement
except ImportError:
    @dataclass
    class FormatRequirement:
        """Fallback dataclass when FormatRequirement is absent in external vulkan_object.py."""
        format: str # The name of the format, e.g. VK_FORMAT_R8G8B8A8_UNORM.
        struct: str # The name of the format properties struct, e.g. VkFormatProperties.
        name: str # The name of the format features member, e.g. optimalTilingFeatures.
        flags: tuple[str, ...] = () # The required format feature flags, empty when the specification requires none.
        depends: (str | None) = None # When set to None, the requirement is unconditional. Otherwise, it uses the 'depends' syntax of vk.xml.

    vulkan_object.FormatRequirement = FormatRequirement


# Flags of core property requirements that drivers report inconsistently, because they were added to the
# specification after the initial release of the functionality:
# Maps (struct_name, member_name) -> (flags, reason)
# When combined with the flags defined by a profile (e.g. from device reports), these flags are not added
# and 'validate --analyse subcore' reports their absence as informational with the reason.
_SUBGROUP_ROTATE_FLAGS_REASON = (
    "VK_SUBGROUP_FEATURE_ROTATE_BIT and VK_SUBGROUP_FEATURE_ROTATE_CLUSTERED_BIT were added in version 2 of "
    "VK_KHR_shader_subgroup_rotate after its initial release, so drivers may not report them"
)
INCONSISTENTLY_REPORTED_CORE_FLAGS: dict[tuple[str, str], tuple[frozenset[str], str]] = {
    ('VkPhysicalDeviceSubgroupProperties', 'supportedOperations'): (
        frozenset({'VK_SUBGROUP_FEATURE_ROTATE_BIT', 'VK_SUBGROUP_FEATURE_ROTATE_CLUSTERED_BIT'}),
        _SUBGROUP_ROTATE_FLAGS_REASON
    ),
    ('VkPhysicalDeviceVulkan11Properties', 'subgroupSupportedOperations'): (
        frozenset({'VK_SUBGROUP_FEATURE_ROTATE_BIT', 'VK_SUBGROUP_FEATURE_ROTATE_CLUSTERED_BIT'}),
        _SUBGROUP_ROTATE_FLAGS_REASON
    ),
}


# Workarounds for incorrect limittypes in vk.xml:
# Maps struct_name -> { member_name: intended_limittype }
# TODO: Report each of these vk.xml limittype errors to Khronos and remove the entry once vk.xml is fixed.
VK_XML_PROPERTY_LIMIT_TYPE_WORKAROUNDS: dict[str, dict[str, str]] = {
    # -------------------------------------------------------------------------
    # 1. Ray Tracing (NV & KHR)
    # -------------------------------------------------------------------------
    'VkPhysicalDeviceRayTracingPropertiesNV': {
        # Device must support at least this handle size (Spec: min -> vk.xml: max)
        'shaderGroupHandleSize': 'max',
        # Required base alignment; driver requirement must not exceed this (Spec: max -> vk.xml: min,pot)
        'shaderGroupBaseAlignment': 'min,pot',
    },
    'VkPhysicalDeviceRayTracingPipelinePropertiesKHR': {
        # Alignment constraint on shader binding tables (Spec: max -> vk.xml: min,pot)
        'shaderGroupBaseAlignment': 'min,pot',
        # Driver cannot demand more than 64 bytes for replay data (Spec: max -> vk.xml: min)
        'shaderGroupHandleCaptureReplaySize': 'min',
    },

    # -------------------------------------------------------------------------
    # 2. Descriptor Buffer Properties (VK_EXT_descriptor_buffer)
    # -------------------------------------------------------------------------
    'VkPhysicalDeviceDescriptorBufferPropertiesEXT': {
        # Spec Required Limits Table: 256, Limit Type: max (driver cannot demand > 256).
        # TODO: Clarify this wording: the spec 'max' limit type means the reported value must be <= 256,
        # which is vk.xml 'min' (smaller is more capable).
        # In vk.xml this is mislabeled 'noauto' due to missing 'min*' prefix.
        'descriptorBufferOffsetAlignment': 'min,pot',

        # Spec Required Limits Table: 64, Limit Type: max (driver cannot demand > 64 bytes).
        # TODO: Clarify this wording: the spec 'max' limit type means the reported value must be <= 64,
        # which is vk.xml 'min' (smaller is more capable).
        # In vk.xml these are mislabeled 'noauto' because they end in 'DataSize'.
        'bufferCaptureReplayDescriptorDataSize': 'min',
        'imageCaptureReplayDescriptorDataSize': 'min',
        'imageViewCaptureReplayDescriptorDataSize': 'min',
        'samplerCaptureReplayDescriptorDataSize': 'min',
        'accelerationStructureCaptureReplayDescriptorDataSize': 'min',
    },

    # -------------------------------------------------------------------------
    # 3. Mesh Shader Properties (VK_EXT_mesh_shader)
    # -------------------------------------------------------------------------
    'VkPhysicalDeviceMeshShaderPropertiesEXT': {
        # Allocation step granularities (Spec Required Limit: 1, Limit Type: max).
        # TODO: Fix this comment: the Required Limits table lists 32 (Limit Type: max), not 1.
        # In vk.xml, VkPhysicalDeviceMeshShaderPropertiesNV uses 'min,mul',
        # but EXT was erroneously left as 'noauto'.
        'meshOutputPerVertexGranularity': 'min,mul',
        'meshOutputPerPrimitiveGranularity': 'min,mul',

        # Performance hints, not capabilities: a larger preferred workgroup size or a
        # VK_TRUE preference is not "more capable". The spec lists them as
        # implementation-dependent with no Required Limit.
        # In vk.xml these are mislabeled 'max'.
        'maxPreferredTaskWorkGroupInvocations': 'exact',
        'maxPreferredMeshWorkGroupInvocations': 'exact',
        'prefersLocalInvocationVertexOutput': 'exact',
        'prefersLocalInvocationPrimitiveOutput': 'exact',
        'prefersCompactVertexOutput': 'exact',
        'prefersCompactPrimitiveOutput': 'exact',
    },

    # -------------------------------------------------------------------------
    # 4. Maintenance 6 Properties (VK_KHR_maintenance6 / Vulkan 1.4)
    # -------------------------------------------------------------------------
    'VkPhysicalDeviceMaintenance6Properties': {
        # Number of combined image sampler descriptors the implementation uses for
        # formats requiring a sampler Y'CbCr conversion: a fixed implementation
        # property, not a capability. The spec has no Required Limit for it.
        # In vk.xml this is mislabeled 'max'.
        'maxCombinedImageSamplerDescriptorCount': 'exact',
    },
    'VkPhysicalDeviceVulkan14Properties': {
        # Same member as VkPhysicalDeviceMaintenance6Properties (promoted to Vulkan 1.4).
        'maxCombinedImageSamplerDescriptorCount': 'exact',
    },

    # -------------------------------------------------------------------------
    # 5. Core Limits
    # -------------------------------------------------------------------------
    'VkPhysicalDeviceLimits': {
        # Duration of a timestamp increment: an implementation property, not a capability.
        # The Required Limits table lists it with the 'duration' limit type, without a required value.
        # In vk.xml this is mislabeled 'min,mul'.
        'timestampPeriod': 'noauto',
    },
}


DEFAULT_CORE_PROPERTY_REQUIREMENTS: dict[str, list[PropertyRequirement]] = {
    'VK_VERSION_1_0': [
        # Baseline limits without feature dependencies
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension1D', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension2D', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension3D', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimensionCube', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageArrayLayers', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTexelBufferElements', '65536', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxUniformBufferRange', '16384', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxStorageBufferRange', '134217728', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPushConstantsSize', '128', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxMemoryAllocationCount', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSamplerAllocationCount', '4000', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'bufferImageGranularity', '131072', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxBoundDescriptorSets', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorSamplers', '16', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorUniformBuffers', '12', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorStorageBuffers', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorSampledImages', '16', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorStorageImages', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorInputAttachments', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageResources', '44', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetSamplers', '96', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetUniformBuffers', '72', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetUniformBuffersDynamic', '8', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetStorageBuffers', '24', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetStorageBuffersDynamic', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetSampledImages', '96', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetStorageImages', '24', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetInputAttachments', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxVertexInputAttributes', '16', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxVertexInputBindings', '16', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxVertexInputAttributeOffset', '2047', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxVertexInputBindingStride', '2048', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxVertexOutputComponents', '64', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentInputComponents', '64', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentOutputAttachments', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentCombinedOutputResources', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeSharedMemorySize', '16384', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeWorkGroupCount', '65535, 65535, 65535', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeWorkGroupInvocations', '128', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeWorkGroupSize', '128, 128, 64', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'subPixelPrecisionBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'subTexelPrecisionBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'mipmapPrecisionBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSamplerLodBias', '2.0', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxViewportDimensions', '4096, 4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'viewportBoundsRange', '-8192.0, 8191.0', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minMemoryMapAlignment', '64', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minTexelBufferOffsetAlignment', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minUniformBufferOffsetAlignment', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minStorageBufferOffsetAlignment', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minTexelOffset', '-8', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTexelOffset', '7', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFramebufferWidth', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFramebufferHeight', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFramebufferLayers', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'framebufferColorSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'framebufferDepthSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'framebufferStencilSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'framebufferNoAttachmentsSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxColorAttachments', '4', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'sampledImageColorSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'sampledImageIntegerSampleCounts', 'VK_SAMPLE_COUNT_1_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'sampledImageDepthSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'sampledImageStencilSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSampleMaskWords', '1', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'discreteQueuePriorities', '2', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'nonCoherentAtomSize', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'strictLines', 'false', None),
        PropertyRequirement('VkPhysicalDeviceSparseProperties', 'residencyStandard2DBlockShape', 'false', None),
        PropertyRequirement('VkPhysicalDeviceSparseProperties', 'residencyStandard2DMultisampleBlockShape', 'false', None),
        PropertyRequirement('VkPhysicalDeviceSparseProperties', 'residencyStandard3DBlockShape', 'false', None),
        PropertyRequirement('VkPhysicalDeviceSparseProperties', 'residencyAlignedMipSize', 'true', None),
        PropertyRequirement('VkPhysicalDeviceSparseProperties', 'residencyNonResidentStrict', 'false', None),

        # Implementation-dependent
        # The Vulkan specification "Required Limits" table defines no supported nor unsupported value for these
        # limits. Their limit types in the table are not minimum/maximum requirements: 'duration' for timestampPeriod
        # and 'recommendation' for optimalBufferCopyOffsetAlignment and optimalBufferCopyRowPitchAlignment.
        # vk.xml still gives them comparable limittype values ('min,mul' and 'min,pot') so they are neither 'exact'
        # nor 'noauto'. Listing them with a None value marks them as implementation-dependent: no requirement is
        # pulled for them, and they are not filled with an unsupported default value (0, which is not even a valid
        # 'mul' or 'pot' value) when pulling requirements into a VkPhysicalDeviceLimits structure.
        PropertyRequirement('VkPhysicalDeviceLimits', 'timestampPeriod', None, None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'optimalBufferCopyOffsetAlignment', None, None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'optimalBufferCopyRowPitchAlignment', None, None),

        # Device identification, reported by the implementation
        PropertyRequirement('VkPhysicalDeviceProperties', 'apiVersion', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'driverVersion', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'vendorID', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'deviceID', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'deviceType', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'deviceName', None, None),
        PropertyRequirement('VkPhysicalDeviceProperties', 'pipelineCacheUUID', None, None),

        # Unsupported
        PropertyRequirement('VkPhysicalDeviceLimits', 'sparseAddressSpaceSize', '0', '!VkPhysicalDeviceFeatures::sparseBinding'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationGenerationLevel', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationPatchSize', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerVertexInputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerVertexOutputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerPatchOutputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlTotalOutputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationEvaluationInputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationEvaluationOutputComponents', '0', '!VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryShaderInvocations', '0', '!VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryInputComponents', '0', '!VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryOutputComponents', '0', '!VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryOutputVertices', '0', '!VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryTotalOutputComponents', '0', '!VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentDualSrcAttachments', '0', '!VkPhysicalDeviceFeatures::dualSrcBlend'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDrawIndexedIndexValue', '16777215', '!VkPhysicalDeviceFeatures::fullDrawIndexUint32'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDrawIndirectCount', '1', '!VkPhysicalDeviceFeatures::multiDrawIndirect'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSamplerAnisotropy', '1.0', '!VkPhysicalDeviceFeatures::samplerAnisotropy'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxViewports', '1', '!VkPhysicalDeviceFeatures::multiViewport'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minTexelGatherOffset', '0', '!VkPhysicalDeviceFeatures::shaderImageGatherExtended'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTexelGatherOffset', '0', '!VkPhysicalDeviceFeatures::shaderImageGatherExtended'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minInterpolationOffset', '0.0', '!VkPhysicalDeviceFeatures::sampleRateShading'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxInterpolationOffset', '0.0', '!VkPhysicalDeviceFeatures::sampleRateShading'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'subPixelInterpolationOffsetBits', '0', '!VkPhysicalDeviceFeatures::sampleRateShading'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'storageImageSampleCounts', 'VK_SAMPLE_COUNT_1_BIT', '!VkPhysicalDeviceFeatures::shaderStorageImageMultisample'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxClipDistances', '0', '!VkPhysicalDeviceFeatures::shaderClipDistance'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxCullDistances', '0', '!VkPhysicalDeviceFeatures::shaderCullDistance'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxCombinedClipAndCullDistances', '0', '!VkPhysicalDeviceFeatures::shaderCullDistance'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeRange', '1.0, 1.0', '!VkPhysicalDeviceFeatures::largePoints'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'lineWidthRange', '1.0, 1.0', '!VkPhysicalDeviceFeatures::wideLines'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeGranularity', '1.0', '!VkPhysicalDeviceFeatures::largePoints'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'lineWidthGranularity', '1.0', '!VkPhysicalDeviceFeatures::wideLines'),

        # Feature-dependent limits (Table 74 / Required Limits)
        PropertyRequirement('VkPhysicalDeviceLimits', 'minTexelGatherOffset', '-8', 'VkPhysicalDeviceFeatures::shaderImageGatherExtended'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTexelGatherOffset', '7', 'VkPhysicalDeviceFeatures::shaderImageGatherExtended'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'sparseAddressSpaceSize', '2147483648', 'VkPhysicalDeviceFeatures::sparseBinding'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationGenerationLevel', '64', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationPatchSize', '32', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerVertexInputComponents', '64', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerVertexOutputComponents', '64', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlPerPatchOutputComponents', '120', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationControlTotalOutputComponents', '2048', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationEvaluationInputComponents', '64', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxTessellationEvaluationOutputComponents', '64', 'VkPhysicalDeviceFeatures::tessellationShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryShaderInvocations', '32', 'VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryInputComponents', '64', 'VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryOutputComponents', '64', 'VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryOutputVertices', '256', 'VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxGeometryTotalOutputComponents', '1024', 'VkPhysicalDeviceFeatures::geometryShader'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentDualSrcAttachments', '1', 'VkPhysicalDeviceFeatures::dualSrcBlend'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDrawIndexedIndexValue', '4294967295', 'VkPhysicalDeviceFeatures::fullDrawIndexUint32'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDrawIndirectCount', '65535', 'VkPhysicalDeviceFeatures::multiDrawIndirect'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSamplerAnisotropy', '16.0', 'VkPhysicalDeviceFeatures::samplerAnisotropy'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxViewports', '16', 'VkPhysicalDeviceFeatures::multiViewport'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'viewportSubPixelBits', '0', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'minInterpolationOffset', '-0.5', 'VkPhysicalDeviceFeatures::sampleRateShading'),
        # Spec Required Limit: 0.5 - (1 ULP), where the ULP is 1 / 2^subPixelInterpolationOffsetBits.
        # TODO: Hard-coded worst case. Ideally derived from the granularity limit (e.g. a ULP-aware
        # limittype or attribute) rather than baked in here.
        # subPixelInterpolationOffsetBits is required to be at least 4, so the worst-case ULP is 0.0625
        # and 0.5 - 0.0625 = 0.4375 (also the example given in the Required Limits table footnote).
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxInterpolationOffset', '0.4375', 'VkPhysicalDeviceFeatures::sampleRateShading'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'subPixelInterpolationOffsetBits', '4', 'VkPhysicalDeviceFeatures::sampleRateShading'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxClipDistances', '8', 'VkPhysicalDeviceFeatures::shaderClipDistance'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxCullDistances', '8', 'VkPhysicalDeviceFeatures::shaderCullDistance'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxCombinedClipAndCullDistances', '8', 'VkPhysicalDeviceFeatures::shaderCullDistance'),
        # Spec Required Limit: (1.0, 64.0 - ULP), where the ULP is pointSizeGranularity.
        # TODO: Hard-coded worst case. Ideally derived from the granularity limit (e.g. a ULP-aware
        # limittype or attribute) rather than baked in here.
        # pointSizeGranularity is required to be at most 1.0, so the worst case is 64.0 - 1.0 = 63.0.
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeRange', '1.0, 63.0', 'VkPhysicalDeviceFeatures::largePoints'),
        # Spec Required Limit: (1.0, 8.0 - ULP), where the ULP is lineWidthGranularity.
        # TODO: Hard-coded worst case. Ideally derived from the granularity limit (e.g. a ULP-aware
        # limittype or attribute) rather than baked in here.
        # lineWidthGranularity is required to be at most 1.0, so the worst case is 8.0 - 1.0 = 7.0.
        PropertyRequirement('VkPhysicalDeviceLimits', 'lineWidthRange', '1.0, 7.0', 'VkPhysicalDeviceFeatures::wideLines'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeGranularity', '1.0', 'VkPhysicalDeviceFeatures::largePoints'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'lineWidthGranularity', '1.0', 'VkPhysicalDeviceFeatures::wideLines'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'storageImageSampleCounts', 'VK_SAMPLE_COUNT_1_BIT | VK_SAMPLE_COUNT_4_BIT', 'VkPhysicalDeviceFeatures::shaderStorageImageMultisample'),
    ],
    'VK_VERSION_1_1': [
        PropertyRequirement('VkPhysicalDeviceSubgroupProperties', 'subgroupSize', '1', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupProperties', 'supportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupProperties', 'supportedOperations', 'VK_SUBGROUP_FEATURE_BASIC_BIT', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupProperties', 'quadOperationsInAllStages', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMultiviewProperties', 'maxMultiviewViewCount', '6', None),
        PropertyRequirement('VkPhysicalDeviceMultiviewProperties', 'maxMultiviewInstanceIndex', '134217727', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance3Properties', 'maxPerSetDescriptors', '1024', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance3Properties', 'maxMemoryAllocationSize', '1073741824', None),
        PropertyRequirement('VkPhysicalDeviceProtectedMemoryProperties', 'protectedNoFault', None, None),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDevicePointClippingProperties', 'pointClippingBehavior', None, None),
        PropertyRequirement('VkPhysicalDeviceIDProperties', 'deviceUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDProperties', 'driverUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDProperties', 'deviceLUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDProperties', 'deviceNodeMask', None, None),
        PropertyRequirement('VkPhysicalDeviceIDProperties', 'deviceLUIDValid', None, None),
    ],
    'VK_VERSION_1_2': [
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupSize', '1', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupSupportedOperations', 'VK_SUBGROUP_FEATURE_BASIC_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupQuadOperationsInAllStages', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'maxMultiviewViewCount', '6', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'maxMultiviewInstanceIndex', '134217727', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'maxPerSetDescriptors', '1024', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'maxMemoryAllocationSize', '1073741824', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'protectedNoFault', None, None),

        PropertyRequirement('VkPhysicalDeviceSamplerFilterMinmaxProperties', 'filterMinmaxImageComponentMapping', 'false', 'VkPhysicalDeviceVulkan12Features::samplerFilterMinmax'),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolveProperties', 'supportedDepthResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolveProperties', 'supportedStencilResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolveProperties', 'independentResolveNone', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolveProperties', 'independentResolve', 'false', None),
        PropertyRequirement('VkPhysicalDeviceTimelineSemaphoreProperties', 'maxTimelineSemaphoreValueDifference', '2147483647', 'VkPhysicalDeviceTimelineSemaphoreFeatures::timelineSemaphore'),

        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderSignedZeroInfNanPreserveFloat16', 'false', 'VkPhysicalDeviceShaderFloat16Int8Features::shaderFloat16'),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderSignedZeroInfNanPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderSignedZeroInfNanPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormPreserveFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormFlushToZeroFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormFlushToZeroFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderDenormFlushToZeroFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTEFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTEFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTEFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTZFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTZFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'shaderRoundingModeRTZFloat64', 'false', None),

        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'filterMinmaxImageComponentMapping', 'false', 'VkPhysicalDeviceVulkan12Features::samplerFilterMinmax'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSignedZeroInfNanPreserveFloat16', 'false', 'VkPhysicalDeviceVulkan12Features::shaderFloat16'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSignedZeroInfNanPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSignedZeroInfNanPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormPreserveFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormFlushToZeroFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormFlushToZeroFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderDenormFlushToZeroFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTEFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTEFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTEFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTZFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTZFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderRoundingModeRTZFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderUniformBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSampledImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderStorageBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderStorageImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderInputAttachmentArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'robustBufferAccessUpdateAfterBind', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'quadDivergentImplicitLod', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'supportedDepthResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'supportedStencilResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'independentResolveNone', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'independentResolve', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxTimelineSemaphoreValueDifference', '2147483647', 'VkPhysicalDeviceVulkan12Features::timelineSemaphore'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'framebufferIntegerColorSampleCounts', 'VK_SAMPLE_COUNT_1_BIT', None),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'deviceUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'driverUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'deviceLUID', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'deviceNodeMask', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'deviceLUIDValid', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'pointClippingBehavior', None, None),

        PropertyRequirement('VkPhysicalDeviceDriverProperties', 'driverID', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverProperties', 'driverName', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverProperties', 'driverInfo', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverProperties', 'conformanceVersion', None, None),

        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'denormBehaviorIndependence', None, None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsProperties', 'roundingModeIndependence', None, None),

        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'driverID', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'driverName', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'driverInfo', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'conformanceVersion', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'denormBehaviorIndependence', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'roundingModeIndependence', None, None),

        # Unsupported
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxUpdateAfterBindDescriptorsInAllPools', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindSamplers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindUniformBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindStorageBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindSampledImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindStorageImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindInputAttachments', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageUpdateAfterBindResources', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindSamplers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindUniformBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindUniformBuffersDynamic', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageBuffersDynamic', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindSampledImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindInputAttachments', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'filterMinmaxSingleComponentFormats', 'false', '!VkPhysicalDeviceVulkan12Features::samplerFilterMinmax'),

        # Feature-dependent limits (Table 74 / Required Limits)
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxUpdateAfterBindDescriptorsInAllPools', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindSamplers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindUniformBuffers', '12', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindStorageBuffers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindSampledImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindStorageImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageDescriptorUpdateAfterBindInputAttachments', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxPerStageUpdateAfterBindResources', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindSamplers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindUniformBuffers', '72', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindUniformBuffersDynamic', '8', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageBuffers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageBuffersDynamic', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindSampledImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindStorageImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'maxDescriptorSetUpdateAfterBindInputAttachments', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'filterMinmaxSingleComponentFormats', 'true', 'VkPhysicalDeviceVulkan12Features::samplerFilterMinmax'),

        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'shaderUniformBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'shaderSampledImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'shaderStorageBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'shaderStorageImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'shaderInputAttachmentArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'robustBufferAccessUpdateAfterBind', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'quadDivergentImplicitLod', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxUpdateAfterBindDescriptorsInAllPools', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindSamplers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindUniformBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindStorageBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindSampledImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindStorageImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindInputAttachments', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageUpdateAfterBindResources', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindSamplers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindUniformBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindUniformBuffersDynamic', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageBuffers', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageBuffersDynamic', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindSampledImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageImages', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindInputAttachments', '0', '!VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxUpdateAfterBindDescriptorsInAllPools', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindSamplers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindUniformBuffers', '12', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindStorageBuffers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindSampledImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindStorageImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageDescriptorUpdateAfterBindInputAttachments', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxPerStageUpdateAfterBindResources', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindSamplers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindUniformBuffers', '72', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindUniformBuffersDynamic', '8', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageBuffers', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageBuffersDynamic', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindSampledImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindStorageImages', '500000', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingProperties', 'maxDescriptorSetUpdateAfterBindInputAttachments', '4', 'VkPhysicalDeviceVulkan12Features::descriptorIndexing'),
    ],
    'VK_VERSION_1_3': [
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxInlineUniformBlockSize', '256', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxPerStageDescriptorInlineUniformBlocks', '4', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxPerStageDescriptorUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxDescriptorSetInlineUniformBlocks', '4', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxDescriptorSetUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxInlineUniformTotalSize', '256', 'VkPhysicalDeviceVulkan13Features::inlineUniformBlock'),

        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockProperties', 'maxInlineUniformBlockSize', '256', 'VkPhysicalDeviceInlineUniformBlockFeatures::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockProperties', 'maxPerStageDescriptorInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeatures::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockProperties', 'maxPerStageDescriptorUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeatures::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockProperties', 'maxDescriptorSetInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeatures::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockProperties', 'maxDescriptorSetUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeatures::inlineUniformBlock'),

        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct8BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct8BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct8BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct4x8BitPackedUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct4x8BitPackedSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct4x8BitPackedMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct16BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct16BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct16BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct32BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct32BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct32BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct64BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct64BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProduct64BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating8BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating8BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating8BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating4x8BitPackedUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating4x8BitPackedSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating4x8BitPackedMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating16BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating16BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating16BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating32BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating32BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating32BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating64BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating64BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'integerDotProductAccumulatingSaturating64BitMixedSignednessAccelerated', 'false', None),

        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct8BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct8BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct8BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct4x8BitPackedUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct4x8BitPackedSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct4x8BitPackedMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct16BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct16BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct16BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct32BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct32BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct32BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct64BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct64BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProduct64BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating8BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating8BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating8BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating4x8BitPackedUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating4x8BitPackedSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating4x8BitPackedMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating16BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating16BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating16BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating32BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating32BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating32BitMixedSignednessAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating64BitUnsignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating64BitSignedAccelerated', 'false', None),
        PropertyRequirement('VkPhysicalDeviceShaderIntegerDotProductProperties', 'integerDotProductAccumulatingSaturating64BitMixedSignednessAccelerated', 'false', None),

        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxBufferSize', '1073741824', 'VkPhysicalDeviceVulkan13Features::maintenance4'),

        PropertyRequirement('VkPhysicalDeviceMaintenance4Properties', 'maxBufferSize', '1073741824', 'VkPhysicalDeviceMaintenance4Features::maintenance4'),

        # The Vulkan specification defines no requirement for these limits, but their vk.xml limittype ('max' and
        # 'bitmask') makes the unsupported default value (0 and no bit) a valid value: they are populated as default
        # values, not pulled as requirements when promoting a profile to a higher Vulkan version.
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxComputeWorkgroupSubgroups', '0', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlProperties', 'maxComputeWorkgroupSubgroups', '0', None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'requiredSubgroupSizeStages', '0', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlProperties', 'requiredSubgroupSizeStages', '0', None),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'minSubgroupSize', None, None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlProperties', 'minSubgroupSize', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'maxSubgroupSize', None, None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlProperties', 'maxSubgroupSize', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'storageTexelBufferOffsetAlignmentBytes', None, None),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentProperties', 'storageTexelBufferOffsetAlignmentBytes', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'storageTexelBufferOffsetSingleTexelAlignment', None, None),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentProperties', 'storageTexelBufferOffsetSingleTexelAlignment', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'uniformTexelBufferOffsetAlignmentBytes', None, None),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentProperties', 'uniformTexelBufferOffsetAlignmentBytes', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan13Properties', 'uniformTexelBufferOffsetSingleTexelAlignment', None, None),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentProperties', 'uniformTexelBufferOffsetSingleTexelAlignment', None, None),
    ],
    'VK_VERSION_1_4': [
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension1D', '8192', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension2D', '8192', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimension3D', '512', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageDimensionCube', '8192', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxImageArrayLayers', '2048', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxUniformBufferRange', '65536', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPushConstantsSize', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'bufferImageGranularity', '4096', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxBoundDescriptorSets', '7', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageDescriptorUniformBuffers', '15', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxPerStageResources', '200', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetUniformBuffers', '90', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetStorageBuffers', '96', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxDescriptorSetStorageImages', '144', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFragmentCombinedOutputResources', '16', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeWorkGroupInvocations', '256', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxComputeWorkGroupSize', '256, 256, 64', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'subTexelPrecisionBits', '8', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'mipmapPrecisionBits', '6', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxSamplerLodBias', '14.0', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxViewportDimensions', '7680, 7680', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'viewportBoundsRange', '-15360.0, 15359.0', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFramebufferWidth', '7680', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxFramebufferHeight', '7680', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'maxColorAttachments', '8', None),
        PropertyRequirement('VkPhysicalDeviceLimits', 'timestampComputeAndGraphics', 'true', None),
        # Spec Required Limit (Vulkan 1.4): (1.0, 256.0 - pointSizeGranularity).
        # TODO: Hard-coded worst case. Ideally derived from the granularity limit (e.g. a ULP-aware
        # limittype or attribute) rather than baked in here.
        # Vulkan 1.4 requires pointSizeGranularity to be at most 0.125, so the worst case is 256.0 - 0.125 = 255.875.
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeRange', '1.0, 255.875', 'VkPhysicalDeviceFeatures::largePoints'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'pointSizeGranularity', '0.125', 'VkPhysicalDeviceFeatures::largePoints'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'lineWidthGranularity', '0.5', 'VkPhysicalDeviceFeatures::wideLines'),
        PropertyRequirement('VkPhysicalDeviceLimits', 'standardSampleLocations', 'true', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan11Properties', 'subgroupSupportedOperations', 'VK_SUBGROUP_FEATURE_BASIC_BIT | VK_SUBGROUP_FEATURE_CLUSTERED_BIT | VK_SUBGROUP_FEATURE_ROTATE_BIT | VK_SUBGROUP_FEATURE_ROTATE_CLUSTERED_BIT', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupProperties', 'supportedOperations', 'VK_SUBGROUP_FEATURE_BASIC_BIT | VK_SUBGROUP_FEATURE_CLUSTERED_BIT | VK_SUBGROUP_FEATURE_ROTATE_BIT | VK_SUBGROUP_FEATURE_ROTATE_CLUSTERED_BIT', None),
        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSignedZeroInfNanPreserveFloat32', 'true', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'lineSubPixelPrecisionBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceLineRasterizationProperties', 'lineSubPixelPrecisionBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'maxPushDescriptors', '32', None),
        PropertyRequirement('VkPhysicalDevicePushDescriptorProperties', 'maxPushDescriptors', '32', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'dynamicRenderingLocalReadDepthStencilAttachments', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'dynamicRenderingLocalReadMultisampledAttachments', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'earlyFragmentMultisampleCoverageAfterSampleCounting', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'earlyFragmentSampleMaskTestBeforeSampleCounting', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'depthStencilSwizzleOneSupport', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'polygonModePointSize', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'nonStrictSinglePixelWideLinesUseParallelogram', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'nonStrictWideLinesUseParallelogram', 'false', None),

        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'earlyFragmentMultisampleCoverageAfterSampleCounting', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'earlyFragmentSampleMaskTestBeforeSampleCounting', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'depthStencilSwizzleOneSupport', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'polygonModePointSize', None, None),
        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'nonStrictSinglePixelWideLinesUseParallelogram', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance5Properties', 'nonStrictWideLinesUseParallelogram', 'false', None),

        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'blockTexelViewCompatibleMultipleLayers', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'maxCombinedImageSamplerDescriptorCount', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'fragmentShadingRateClampCombinerInputs', 'false', None),

        PropertyRequirement('VkPhysicalDeviceMaintenance6Properties', 'blockTexelViewCompatibleMultipleLayers', 'false', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance6Properties', 'maxCombinedImageSamplerDescriptorCount', None, None),
        PropertyRequirement('VkPhysicalDeviceMaintenance6Properties', 'fragmentShadingRateClampCombinerInputs', 'false', None),

        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'maxVertexAttribDivisor', '65535', None),
        PropertyRequirement('VkPhysicalDeviceVertexAttributeDivisorProperties', 'maxVertexAttribDivisor', '65535', None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'supportsNonZeroFirstInstance', 'false', None),
        PropertyRequirement('VkPhysicalDeviceVertexAttributeDivisorProperties', 'supportsNonZeroFirstInstance', 'false', None),
        
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'copySrcLayoutCount', None, None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'copySrcLayoutCount', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'pCopySrcLayouts', None, None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'pCopySrcLayouts', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'copyDstLayoutCount', None, None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'copyDstLayoutCount', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'pCopyDstLayouts', None, None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'pCopyDstLayouts', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'identicalMemoryTypeRequirements', 'false', None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'identicalMemoryTypeRequirements', 'false', None),
        
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'optimalTilingLayoutUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceHostImageCopyProperties', 'optimalTilingLayoutUUID', None, None),

        PropertyRequirement('VkPhysicalDeviceVulkan12Properties', 'shaderSignedZeroInfNanPreserveFloat16', 'true', 'VkPhysicalDeviceVulkan12Features::shaderFloat16'),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'defaultRobustnessStorageBuffers', None, None),
        PropertyRequirement('VkPhysicalDevicePipelineRobustnessProperties', 'defaultRobustnessStorageBuffers', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'defaultRobustnessUniformBuffers', None, None),
        PropertyRequirement('VkPhysicalDevicePipelineRobustnessProperties', 'defaultRobustnessUniformBuffers', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'defaultRobustnessVertexInputs', None, None),
        PropertyRequirement('VkPhysicalDevicePipelineRobustnessProperties', 'defaultRobustnessVertexInputs', None, None),
        PropertyRequirement('VkPhysicalDeviceVulkan14Properties', 'defaultRobustnessImages', None, None),
        PropertyRequirement('VkPhysicalDevicePipelineRobustnessProperties', 'defaultRobustnessImages', None, None),
    ]
}

DEFAULT_EXTENSION_PROPERTY_REQUIREMENTS: dict[str, list[PropertyRequirement]] = {
    'VK_KHR_driver_properties': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceDriverPropertiesKHR', 'driverID', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverPropertiesKHR', 'driverName', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverPropertiesKHR', 'driverInfo', None, None),
        PropertyRequirement('VkPhysicalDeviceDriverPropertiesKHR', 'conformanceVersion', None, None),
    ],
    'VK_KHR_external_memory_capabilities': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceIDPropertiesKHR', 'deviceUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDPropertiesKHR', 'driverUUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDPropertiesKHR', 'deviceLUID', None, None),
        PropertyRequirement('VkPhysicalDeviceIDPropertiesKHR', 'deviceNodeMask', None, None),
        PropertyRequirement('VkPhysicalDeviceIDPropertiesKHR', 'deviceLUIDValid', None, None),
    ],
    'VK_KHR_maintenance3': [
        PropertyRequirement('VkPhysicalDeviceMaintenance3PropertiesKHR', 'maxPerSetDescriptors', '1024', None),
        PropertyRequirement('VkPhysicalDeviceMaintenance3PropertiesKHR', 'maxMemoryAllocationSize', '1073741824', None),
    ],
    'VK_KHR_maintenance4': [
        PropertyRequirement('VkPhysicalDeviceMaintenance4PropertiesKHR', 'maxBufferSize', '1073741824', 'VkPhysicalDeviceMaintenance4FeaturesKHR::maintenance4'),
    ],
    'VK_KHR_maintenance5': [
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'earlyFragmentMultisampleCoverageAfterSampleCounting', 'false', 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'earlyFragmentSampleMaskTestBeforeSampleCounting', 'false', 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'depthStencilSwizzleOneSupport', 'false', 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'polygonModePointSize', None, 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'nonStrictSinglePixelWideLinesUseParallelogram', 'false', 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
        PropertyRequirement('VkPhysicalDeviceMaintenance5PropertiesKHR', 'nonStrictWideLinesUseParallelogram', 'false', 'VkPhysicalDeviceMaintenance5FeaturesKHR::maintenance5'),
    ],
    'VK_KHR_maintenance6': [
        PropertyRequirement('VkPhysicalDeviceMaintenance6PropertiesKHR', 'blockTexelViewCompatibleMultipleLayers', 'false', 'VkPhysicalDeviceMaintenance6FeaturesKHR::maintenance6'),
        PropertyRequirement('VkPhysicalDeviceMaintenance6PropertiesKHR', 'maxCombinedImageSamplerDescriptorCount', None, 'VkPhysicalDeviceMaintenance6FeaturesKHR::maintenance6'),
        PropertyRequirement('VkPhysicalDeviceMaintenance6PropertiesKHR', 'fragmentShadingRateClampCombinerInputs', 'false', 'VkPhysicalDeviceMaintenance6FeaturesKHR::maintenance6'),
    ],
    'VK_KHR_maintenance7': [
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'separateDepthStencilAttachmentAccess', 'false', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetTotalUniformBuffersDynamic', '8', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetTotalStorageBuffersDynamic', '4', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetTotalBuffersDynamic', '12', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetUpdateAfterBindTotalUniformBuffersDynamic', '8', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetUpdateAfterBindTotalStorageBuffersDynamic', '4', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'maxDescriptorSetUpdateAfterBindTotalBuffersDynamic', '12', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),
        PropertyRequirement('VkPhysicalDeviceMaintenance7PropertiesKHR', 'robustFragmentShadingRateAttachmentAccess', 'false', 'VkPhysicalDeviceMaintenance7FeaturesKHR::maintenance7'),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceLayeredApiPropertiesListKHR', 'layeredApiCount', None, None),
        PropertyRequirement('VkPhysicalDeviceLayeredApiPropertiesListKHR', 'pLayeredApis', None, None),
    ],
    'VK_KHR_maintenance9': [
        PropertyRequirement('VkPhysicalDeviceMaintenance9PropertiesKHR', 'image2DViewOf3DSparse', 'false', 'VkPhysicalDeviceMaintenance9FeaturesKHR::maintenance9'),
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceMaintenance9PropertiesKHR', 'defaultVertexAttributeValue', None, 'VkPhysicalDeviceMaintenance9FeaturesKHR::maintenance9'),
    ],
    'VK_KHR_maintenance10': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceMaintenance10PropertiesKHR', 'rgba4OpaqueBlackSwizzled', None, 'VkPhysicalDeviceMaintenance10FeaturesKHR::maintenance10'),
        PropertyRequirement('VkPhysicalDeviceMaintenance10PropertiesKHR', 'resolveSrgbFormatAppliesTransferFunction', None, 'VkPhysicalDeviceMaintenance10FeaturesKHR::maintenance10'),
        PropertyRequirement('VkPhysicalDeviceMaintenance10PropertiesKHR', 'resolveSrgbFormatSupportsTransferFunctionControl', 'false', 'VkPhysicalDeviceMaintenance10FeaturesKHR::maintenance10'),
    ],
    'VK_KHR_maintenance12': [
        # Spec requires at least maxPerStageDescriptorInputAttachments, whose core minimum is 4
        PropertyRequirement('VkPhysicalDeviceMaintenance12PropertiesKHR', 'maxInputAttachmentIndex', '4', 'VkPhysicalDeviceMaintenance12FeaturesKHR::maintenance12'),
    ],

    'VK_KHR_copy_memory_indirect': [
        # TODO: The spec requires supportedQueues to "return at least one supported queue type" when
        # indirectMemoryCopy or indirectMemoryToImageCopy is supported, without saying which one.
        # A profile can only require specific bits, so this cannot be expressed: requiring any given
        # bit would reject conformant devices. Left as implementation-dependent until profiles can
        # express "at least one of" requirements.
        PropertyRequirement('VkPhysicalDeviceCopyMemoryIndirectPropertiesKHR', 'supportedQueues', None, 'VkPhysicalDeviceCopyMemoryIndirectFeaturesKHR::indirectMemoryCopy,VkPhysicalDeviceCopyMemoryIndirectFeaturesKHR::indirectMemoryToImageCopy'),
    ],
    'VK_KHR_compute_shader_derivatives': [
        PropertyRequirement('VkPhysicalDeviceComputeShaderDerivativesPropertiesKHR', 'meshAndTaskShaderDerivatives', 'false', None),
    ],
    'VK_KHR_cooperative_matrix': [
        PropertyRequirement('VkPhysicalDeviceCooperativeMatrixPropertiesKHR', 'cooperativeMatrixSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', 'VkPhysicalDeviceCooperativeMatrixFeaturesKHR::cooperativeMatrix'),
    ],
    'VK_KHR_device_fault': [
        PropertyRequirement('VkPhysicalDeviceFaultPropertiesKHR', 'maxDeviceFaultCount', '0', '!VkPhysicalDeviceFaultFeaturesKHR::deviceFault'),
        
        PropertyRequirement('VkPhysicalDeviceFaultPropertiesKHR', 'maxDeviceFaultCount', '1', 'VkPhysicalDeviceFaultFeaturesKHR::deviceFault'),
    ],
    'VK_KHR_fragment_shader_barycentric': [
        PropertyRequirement('VkPhysicalDeviceFragmentShaderBarycentricPropertiesKHR', 'triStripVertexOrderIndependentOfProvokingVertex', 'false', 'VkPhysicalDeviceFragmentShaderBarycentricFeaturesKHR::fragmentShaderBarycentric'),
    ],
    'VK_KHR_opacity_micromap': [
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesKHR', 'maxOpacity2StateSubdivisionLevel', '3', 'VkPhysicalDeviceOpacityMicromapFeaturesKHR::micromap'),
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesKHR', 'maxOpacity4StateSubdivisionLevel', '3', 'VkPhysicalDeviceOpacityMicromapFeaturesKHR::micromap'),
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesKHR', 'maxOpacityLossy4StateSubdivisionLevel', '3', 'VkPhysicalDeviceOpacityMicromapFeaturesKHR::micromap'),
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesKHR', 'maxMicromapTriangles', '134217728', 'VkPhysicalDeviceOpacityMicromapFeaturesKHR::micromap'),
    ],
    'VK_KHR_performance_query': [
        PropertyRequirement('VkPhysicalDevicePerformanceQueryPropertiesKHR', 'allowCommandBufferQueryCopies', 'false', 'VkPhysicalDevicePerformanceQueryFeaturesKHR::performanceCounterQueryPools'),
    ],
    'VK_KHR_pipeline_binary': [
        PropertyRequirement('VkPhysicalDevicePipelineBinaryPropertiesKHR', 'pipelineBinaryInternalCache', 'false', 'VkPhysicalDevicePipelineBinaryFeaturesKHR::pipelineBinaries'),
        PropertyRequirement('VkPhysicalDevicePipelineBinaryPropertiesKHR', 'pipelineBinaryInternalCacheControl', 'false', 'VkPhysicalDevicePipelineBinaryFeaturesKHR::pipelineBinaries'),
        PropertyRequirement('VkPhysicalDevicePipelineBinaryPropertiesKHR', 'pipelineBinaryPrefersInternalCache', 'false', 'VkPhysicalDevicePipelineBinaryFeaturesKHR::pipelineBinaries'),
        PropertyRequirement('VkPhysicalDevicePipelineBinaryPropertiesKHR', 'pipelineBinaryPrecompiledInternalCache', 'false', 'VkPhysicalDevicePipelineBinaryFeaturesKHR::pipelineBinaries'),
        PropertyRequirement('VkPhysicalDevicePipelineBinaryPropertiesKHR', 'pipelineBinaryCompressedData', 'false', 'VkPhysicalDevicePipelineBinaryFeaturesKHR::pipelineBinaries'),
    ],
    'VK_KHR_portability_subset': [
        PropertyRequirement('VkPhysicalDevicePortabilitySubsetPropertiesKHR', 'minVertexInputBindingStrideAlignment', None, 'VK_KHR_portability_subset'),
    ],
    'VK_KHR_shader_abort': [
        PropertyRequirement('VkPhysicalDeviceShaderAbortPropertiesKHR', 'maxShaderAbortMessageSize', '0', '!VkPhysicalDeviceShaderAbortFeaturesKHR::shaderAbort'),
        PropertyRequirement('VkPhysicalDeviceShaderAbortPropertiesKHR', 'maxShaderAbortMessageSize', '65536', 'VkPhysicalDeviceShaderAbortFeaturesKHR::shaderAbort'),
    ],
    'VK_KHR_multiview': [
        PropertyRequirement('VkPhysicalDeviceMultiviewPropertiesKHR', 'maxMultiviewViewCount', '6', 'VkPhysicalDeviceMultiviewFeaturesKHR::multiview'),
        PropertyRequirement('VkPhysicalDeviceMultiviewPropertiesKHR', 'maxMultiviewInstanceIndex', '134217727', 'VkPhysicalDeviceMultiviewFeaturesKHR::multiview'),
    ],
    'VK_EXT_graphics_pipeline_library': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceGraphicsPipelineLibraryPropertiesEXT', 'graphicsPipelineLibraryFastLinking', 'false', 'VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT::graphicsPipelineLibrary'),
        PropertyRequirement('VkPhysicalDeviceGraphicsPipelineLibraryPropertiesEXT', 'graphicsPipelineLibraryIndependentInterpolationDecoration', 'false', 'VkPhysicalDeviceGraphicsPipelineLibraryFeaturesEXT::graphicsPipelineLibrary'),
    ],
    'VK_KHR_push_descriptor': [
        PropertyRequirement('VkPhysicalDevicePushDescriptorPropertiesKHR', 'maxPushDescriptors', '32', None),
    ],
    'VK_KHR_line_rasterization': [
        PropertyRequirement('VkPhysicalDeviceLineRasterizationPropertiesKHR', 'lineSubPixelPrecisionBits', '4', None),
    ],
    'VK_KHR_vertex_attribute_divisor': [
        PropertyRequirement('VkPhysicalDeviceVertexAttributeDivisorPropertiesKHR', 'maxVertexAttribDivisor', '65535', None),
    ],
    'VK_KHR_ray_tracing_pipeline': [
        # TODO: vk.xml limittype is 'exact', yet the Required Limits table lists 32 (Limit Type: exact)
        # without saying whether every implementation must report exactly 32 or only that 32 is
        # the size applications can rely on. Left as implementation-dependent until clarified.
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'shaderGroupHandleSize', None, None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'maxRayRecursionDepth', '1', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'maxShaderGroupStride', '4096', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'shaderGroupBaseAlignment', '64', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'shaderGroupHandleCaptureReplaySize', '64', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'maxRayDispatchInvocationCount', '1073741824', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'shaderGroupHandleAlignment', '32', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPipelinePropertiesKHR', 'maxRayHitAttributeSize', '32', None),
    ],
    'VK_KHR_acceleration_structure': [
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxGeometryCount', '16777215', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxInstanceCount', '16777215', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxPrimitiveCount', '536870911', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxPerStageDescriptorAccelerationStructures', '16', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxPerStageDescriptorUpdateAfterBindAccelerationStructures', '500000', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxDescriptorSetAccelerationStructures', '16', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'maxDescriptorSetUpdateAfterBindAccelerationStructures', '500000', None),
        PropertyRequirement('VkPhysicalDeviceAccelerationStructurePropertiesKHR', 'minAccelerationStructureScratchOffsetAlignment', '256', None),
    ],
    'VK_KHR_fragment_shading_rate': [
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'minFragmentShadingRateAttachmentTexelSize', '0, 0', '!VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'minFragmentShadingRateAttachmentTexelSize', '32, 32', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateAttachmentTexelSize', '0, 0', '!VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateAttachmentTexelSize', '8, 8', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateAttachmentTexelSizeAspectRatio', '0', '!VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateAttachmentTexelSizeAspectRatio', '1', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'primitiveFragmentShadingRateWithMultipleViewports', None, 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::primitiveFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'layeredShadingRateAttachments', None, 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::attachmentFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateNonTrivialCombinerOps', None, 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentSize', '2, 2', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentSizeAspectRatio', '2', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateCoverageSamples', '16', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'maxFragmentShadingRateRasterizationSamples', 'VK_SAMPLE_COUNT_4_BIT', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithShaderDepthStencilWrites', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithSampleMask', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithShaderSampleMask', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithConservativeRasterization', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithFragmentShaderInterlock', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateWithCustomSampleLocations', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRatePropertiesKHR', 'fragmentShadingRateStrictMultiplyCombiner', 'false', 'VkPhysicalDeviceFragmentShadingRateFeaturesKHR::pipelineFragmentShadingRate'),
    ],
    'VK_KHR_depth_stencil_resolve': [
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolvePropertiesKHR', 'supportedDepthResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolvePropertiesKHR', 'supportedStencilResolveModes', 'VK_RESOLVE_MODE_SAMPLE_ZERO_BIT', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolvePropertiesKHR', 'independentResolveNone', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDepthStencilResolvePropertiesKHR', 'independentResolve', 'false', None),
    ],
    'VK_KHR_timeline_semaphore': [
        PropertyRequirement('VkPhysicalDeviceTimelineSemaphorePropertiesKHR', 'maxTimelineSemaphoreValueDifference', '2147483647', 'VkPhysicalDeviceTimelineSemaphoreFeaturesKHR::timelineSemaphore'),
    ],
    'VK_KHR_shader_float_controls': [
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderSignedZeroInfNanPreserveFloat16', 'false', 'VkPhysicalDeviceShaderFloat16Int8FeaturesKHR::shaderFloat16'),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderSignedZeroInfNanPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderSignedZeroInfNanPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormPreserveFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormPreserveFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormPreserveFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormFlushToZeroFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormFlushToZeroFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderDenormFlushToZeroFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTEFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTEFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTEFloat64', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTZFloat16', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTZFloat32', 'false', None),
        PropertyRequirement('VkPhysicalDeviceFloatControlsPropertiesKHR', 'shaderRoundingModeRTZFloat64', 'false', None),
    ],

    # EXT extensions
    'VK_EXT_descriptor_buffer': [
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxDescriptorBufferBindings', '3', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxResourceDescriptorBufferBindings', '1', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxSamplerDescriptorBufferBindings', '1', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxEmbeddedImmutableSamplerBindings', '1', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxEmbeddedImmutableSamplers', '2032', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'combinedImageSamplerDescriptorSingleArray', 'false', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'bufferlessPushDescriptors', 'false', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'allowSamplerImageViewPostSubmitCreation', 'false', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferDensityMapPropertiesEXT', 'combinedImageSamplerDensityMapDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'descriptorBufferOffsetAlignment', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'bufferCaptureReplayDescriptorDataSize', '64', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'imageCaptureReplayDescriptorDataSize', '64', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'imageViewCaptureReplayDescriptorDataSize', '64', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'samplerCaptureReplayDescriptorDataSize', '64', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'accelerationStructureCaptureReplayDescriptorDataSize', '64', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'samplerDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'combinedImageSamplerDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'sampledImageDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'storageImageDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'uniformTexelBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'robustUniformTexelBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'storageTexelBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'robustStorageTexelBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'uniformBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'robustUniformBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'storageBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'robustStorageBufferDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'inputAttachmentDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'accelerationStructureDescriptorSize', '256', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxSamplerDescriptorBufferRange', '2048 * samplerDescriptorSize', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'maxResourceDescriptorBufferRange', '1015808 * maxResourceDescriptorSize', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'samplerDescriptorBufferAddressSpaceSize', '134217728', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'resourceDescriptorBufferAddressSpaceSize', '134217728', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferPropertiesEXT', 'descriptorBufferAddressSpaceSize', '134217728', 'VkPhysicalDeviceDescriptorBufferFeaturesEXT::descriptorBuffer'),
    ],
    'VK_EXT_descriptor_heap': [
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'samplerHeapAlignment', '65536', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'resourceHeapAlignment', '65536', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'maxSamplerHeapSize', 'max(4000 * samplerDescriptorSize + minSamplerHeapReservedRange, 2048 * samplerDescriptorSize + minSamplerHeapReservedRangeWithEmbedded)', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'maxResourceHeapSize', '1015808 * max(imageDescriptorSize, bufferDescriptorSize) + minResourceHeapReservedRange', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'minSamplerHeapReservedRange', '96 * samplerDescriptorSize', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'minSamplerHeapReservedRangeWithEmbedded', '2048 * samplerDescriptorSize', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'minResourceHeapReservedRange', '32768 * max(imageDescriptorSize, bufferDescriptorSize)', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'samplerDescriptorSize', '32', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'imageDescriptorSize', '64', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'bufferDescriptorSize', '128', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'samplerDescriptorAlignment', 'min(32, samplerDescriptorSize)', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'imageDescriptorAlignment', 'min(64, imageDescriptorSize)', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'bufferDescriptorAlignment', 'min(128, bufferDescriptorSize)', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'maxPushDataSize', '256', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'imageCaptureReplayOpaqueDataSize', None, 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'maxDescriptorHeapEmbeddedSamplers', '2032', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'samplerYcbcrConversionCount', '3', 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'sparseDescriptorHeaps', None, 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapPropertiesEXT', 'protectedDescriptorHeaps', None, 'VkPhysicalDeviceDescriptorHeapFeaturesEXT::descriptorHeap'),
    ],
    'VK_EXT_device_generated_commands': [
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectPipelineCount', '4096', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectSequenceCount', '1048576', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectCommandsTokenCount', '16', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectCommandsTokenOffset', '2047', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectCommandsIndirectStride', '2048', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'supportedIndirectCommandsInputModes', 'VK_INDIRECT_COMMANDS_INPUT_MODE_VULKAN_INDEX_BUFFER_EXT', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'supportedIndirectCommandsShaderStages', 'VK_SHADER_STAGE_COMPUTE_BIT | VK_SHADER_STAGE_VERTEX_BIT | VK_SHADER_STAGE_FRAGMENT_BIT', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'supportedIndirectCommandsShaderStagesPipelineBinding', '0', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'supportedIndirectCommandsShaderStagesShaderBinding', '0', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'deviceGeneratedCommandsTransformFeedback', 'false', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'deviceGeneratedCommandsMultiDrawIndirectCount', 'false', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectShaderObjectCount', '0', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands+!VkPhysicalDeviceShaderObjectFeaturesEXT::shaderObject'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesEXT', 'maxIndirectShaderObjectCount', '4096', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesEXT::deviceGeneratedCommands+VkPhysicalDeviceShaderObjectFeaturesEXT::shaderObject'),
    ],
    'VK_EXT_extended_dynamic_state3': [
        PropertyRequirement('VkPhysicalDeviceExtendedDynamicState3PropertiesEXT', 'dynamicPrimitiveTopologyUnrestricted', None, 'VK_EXT_extended_dynamic_state3'),
    ],
    'VK_EXT_fragment_density_map': [
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMapPropertiesEXT', 'minFragmentDensityTexelSize', '1, 1', 'VkPhysicalDeviceFragmentDensityMapFeaturesEXT::fragmentDensityMap'),
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMapPropertiesEXT', 'maxFragmentDensityTexelSize', '1, 1', 'VkPhysicalDeviceFragmentDensityMapFeaturesEXT::fragmentDensityMap'),
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMapPropertiesEXT', 'fragmentDensityInvocations', None, 'VkPhysicalDeviceFragmentDensityMapFeaturesEXT::fragmentDensityMap'),
    ],
    'VK_EXT_fragment_density_map2': [
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMap2PropertiesEXT', 'maxSubsampledArrayLayers', '2', None),
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMap2PropertiesEXT', 'maxDescriptorSetSubsampledSamplers', '1', None),
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMap2PropertiesEXT', 'subsampledCoarseReconstructionEarlyAccess', None, None),
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMap2PropertiesEXT', 'subsampledLoads', None, None),
    ],
    'VK_EXT_fragment_density_map_offset': [
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMapOffsetPropertiesEXT', 'fragmentDensityOffsetGranularity', '1024, 1024', 'VkPhysicalDeviceFragmentDensityMapOffsetFeaturesEXT::fragmentDensityMapOffset'),
    ],
    'VK_EXT_legacy_vertex_attributes': [
        PropertyRequirement('VkPhysicalDeviceLegacyVertexAttributesPropertiesEXT', 'nativeUnalignedPerformance', 'false', 'VkPhysicalDeviceLegacyVertexAttributesFeaturesEXT::legacyVertexAttributes'),
    ],
    'VK_EXT_map_memory_placed': [
        PropertyRequirement('VkPhysicalDeviceMapMemoryPlacedPropertiesEXT', 'minPlacedMemoryMapAlignment', '65536', 'VkPhysicalDeviceMapMemoryPlacedFeaturesEXT::memoryMapPlaced'),
    ],
    'VK_EXT_memory_decompression': [
        PropertyRequirement('VkPhysicalDeviceMemoryDecompressionPropertiesEXT', 'decompressionMethods', '???', 'VkPhysicalDeviceMemoryDecompressionFeaturesEXT::memoryDecompression'),
        PropertyRequirement('VkPhysicalDeviceMemoryDecompressionPropertiesEXT', 'maxDecompressionIndirectCount', '1', '!VkPhysicalDeviceMemoryDecompressionFeaturesEXT::memoryDecompression'),
        PropertyRequirement('VkPhysicalDeviceMemoryDecompressionPropertiesEXT', 'maxDecompressionIndirectCount', '65535', 'VkPhysicalDeviceMemoryDecompressionFeaturesEXT::memoryDecompression'),
    ],
    'VK_EXT_nested_command_buffer': [
        PropertyRequirement('VkPhysicalDeviceNestedCommandBufferPropertiesEXT', 'maxCommandBufferNestingLevel', '1', 'VkPhysicalDeviceNestedCommandBufferFeaturesEXT::nestedCommandBuffer'),
    ],
    'VK_EXT_opacity_micromap': [
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesEXT', 'maxOpacity2StateSubdivisionLevel', '3', 'VkPhysicalDeviceOpacityMicromapFeaturesEXT::micromap'),
        PropertyRequirement('VkPhysicalDeviceOpacityMicromapPropertiesEXT', 'maxOpacity4StateSubdivisionLevel', '3', 'VkPhysicalDeviceOpacityMicromapFeaturesEXT::micromap'),
    ],
    'VK_EXT_pci_bus_info': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDevicePCIBusInfoPropertiesEXT', 'pciDomain', None, None),
        PropertyRequirement('VkPhysicalDevicePCIBusInfoPropertiesEXT', 'pciBus', None, None),
        PropertyRequirement('VkPhysicalDevicePCIBusInfoPropertiesEXT', 'pciDevice', None, None),
        PropertyRequirement('VkPhysicalDevicePCIBusInfoPropertiesEXT', 'pciFunction', None, None),
    ],
    'VK_EXT_physical_device_drm': [
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'hasPrimary', None, None),
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'hasRender', None, None),
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'primaryMajor', None, None),
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'primaryMinor', None, None),
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'renderMajor', None, None),
        PropertyRequirement('VkPhysicalDeviceDrmPropertiesEXT', 'renderMinor', None, None),
    ],
    'VK_EXT_ray_tracing_invocation_reorder': [
        PropertyRequirement('VkPhysicalDeviceRayTracingInvocationReorderPropertiesEXT', 'maxShaderBindingTableRecordIndex', '268435455', 'VkPhysicalDeviceRayTracingInvocationReorderFeaturesEXT::rayTracingInvocationReorder'),
        PropertyRequirement('VkPhysicalDeviceRayTracingInvocationReorderPropertiesEXT', 'rayTracingInvocationReorderReorderingHint', None, 'VkPhysicalDeviceRayTracingInvocationReorderFeaturesEXT::rayTracingInvocationReorder'),
    ],
    'VK_EXT_shader_long_vector': [
        PropertyRequirement('VkPhysicalDeviceShaderLongVectorPropertiesEXT', 'maxVectorComponents', '1024', 'VkPhysicalDeviceShaderLongVectorFeaturesEXT::longVector'),
    ],
    'VK_EXT_shader_module_identifier': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceShaderModuleIdentifierPropertiesEXT', 'shaderModuleIdentifierAlgorithmUUID', None, 'VkPhysicalDeviceShaderModuleIdentifierFeaturesEXT::shaderModuleIdentifier'),
    ],
    'VK_EXT_shader_object': [
        PropertyRequirement('VkPhysicalDeviceShaderObjectPropertiesEXT', 'shaderBinaryUUID', None, 'VkPhysicalDeviceShaderObjectFeaturesEXT::shaderObject'),
        PropertyRequirement('VkPhysicalDeviceShaderObjectPropertiesEXT', 'shaderBinaryVersion', None, 'VkPhysicalDeviceShaderObjectFeaturesEXT::shaderObject'),
    ],
    'VK_EXT_shader_split_barrier': [
        PropertyRequirement('VkPhysicalDeviceShaderSplitBarrierPropertiesEXT', 'splitBarrierReservedSharedMemory', '8', 'VkPhysicalDeviceShaderSplitBarrierFeaturesEXT::shaderSplitBarrier'),
    ],
    'VK_EXT_shader_tile_image': [
        PropertyRequirement('VkPhysicalDeviceShaderTileImagePropertiesEXT', 'shaderTileImageCoherentReadAccelerated', 'false', 'VkPhysicalDeviceShaderTileImageFeaturesEXT::shaderTileImageColorReadAccess'),
        PropertyRequirement('VkPhysicalDeviceShaderTileImagePropertiesEXT', 'shaderTileImageReadSampleFromPixelRateInvocation', 'false', 'VkPhysicalDeviceShaderTileImageFeaturesEXT::shaderTileImageColorReadAccess'),
        PropertyRequirement('VkPhysicalDeviceShaderTileImagePropertiesEXT', 'shaderTileImageReadFromHelperInvocation', 'false', 'VkPhysicalDeviceShaderTileImageFeaturesEXT::shaderTileImageColorReadAccess'),
    ],
    'VK_EXT_multi_draw': [
        PropertyRequirement('VkPhysicalDeviceMultiDrawPropertiesEXT', 'maxMultiDrawCount', '1024', 'VkPhysicalDeviceMultiDrawFeaturesEXT::multiDraw'),
    ],
    'VK_EXT_sampler_filter_minmax': [
        PropertyRequirement('VkPhysicalDeviceSamplerFilterMinmaxPropertiesEXT', 'filterMinmaxSingleComponentFormats', 'false', None),
        PropertyRequirement('VkPhysicalDeviceSamplerFilterMinmaxPropertiesEXT', 'filterMinmaxImageComponentMapping', 'false', None),
    ],
    'VK_EXT_transform_feedback': [
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackStreams', '1', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackBuffers', '1', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackBufferSize', '134217728', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackStreamDataSize', '512', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackBufferDataSize', '512', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'maxTransformFeedbackBufferDataStride', '512', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'transformFeedbackQueries', 'false', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'transformFeedbackStreamsLinesTriangles', 'false', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'transformFeedbackRasterizationStreamSelect', 'false', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
        PropertyRequirement('VkPhysicalDeviceTransformFeedbackPropertiesEXT', 'transformFeedbackDraw', 'false', 'VkPhysicalDeviceTransformFeedbackFeaturesEXT::transformFeedback'),
    ],
    'VK_EXT_descriptor_indexing': [
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxUpdateAfterBindDescriptorsInAllPools', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'shaderUniformBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'shaderSampledImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'shaderStorageBufferArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'shaderStorageImageArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'shaderInputAttachmentArrayNonUniformIndexingNative', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'quadDivergentImplicitLod', 'false', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindSamplers', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindUniformBuffers', '12', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindStorageBuffers', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindSampledImages', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindStorageImages', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindInputAttachments', '4', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxPerStageUpdateAfterBindResources', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindSamplers', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindUniformBuffers', '72', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindUniformBuffersDynamic', '8', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindStorageBuffers', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindStorageBuffersDynamic', '4', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindSampledImages', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindStorageImages', '500000', None),
        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'maxDescriptorSetUpdateAfterBindInputAttachments', '4', None),

        PropertyRequirement('VkPhysicalDeviceDescriptorIndexingPropertiesEXT', 'robustBufferAccessUpdateAfterBind', 'false', None),
    ],
    'VK_EXT_inline_uniform_block': [
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockPropertiesEXT', 'maxInlineUniformBlockSize', '256', 'VkPhysicalDeviceInlineUniformBlockFeaturesEXT::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockPropertiesEXT', 'maxPerStageDescriptorInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeaturesEXT::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockPropertiesEXT', 'maxPerStageDescriptorUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeaturesEXT::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockPropertiesEXT', 'maxDescriptorSetInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeaturesEXT::inlineUniformBlock'),
        PropertyRequirement('VkPhysicalDeviceInlineUniformBlockPropertiesEXT', 'maxDescriptorSetUpdateAfterBindInlineUniformBlocks', '4', 'VkPhysicalDeviceInlineUniformBlockFeaturesEXT::inlineUniformBlock'),
    ],
    'VK_EXT_subgroup_size_control': [
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlPropertiesEXT', 'minSubgroupSize', '1', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlPropertiesEXT', 'maxSubgroupSize', '1', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlPropertiesEXT', 'maxComputeWorkgroupSubgroups', '0', None),
        PropertyRequirement('VkPhysicalDeviceSubgroupSizeControlPropertiesEXT', 'requiredSubgroupSizeStages', '0', None),
    ],
    'VK_EXT_line_rasterization': [
        PropertyRequirement('VkPhysicalDeviceLineRasterizationPropertiesEXT', 'lineSubPixelPrecisionBits', '4', None),
    ],
    'VK_EXT_custom_border_color': [
        PropertyRequirement('VkPhysicalDeviceCustomBorderColorPropertiesEXT', 'maxCustomBorderColorSamplers', '32', None),
    ],
    'VK_EXT_robustness2': [
        PropertyRequirement('VkPhysicalDeviceRobustness2PropertiesEXT', 'robustStorageBufferAccessSizeAlignment', '4', None),
        PropertyRequirement('VkPhysicalDeviceRobustness2PropertiesEXT', 'robustUniformBufferAccessSizeAlignment', '256', None),
    ],
    'VK_EXT_provoking_vertex': [
        PropertyRequirement('VkPhysicalDeviceProvokingVertexPropertiesEXT', 'provokingVertexModePerPipeline', 'false', None),
        PropertyRequirement('VkPhysicalDeviceProvokingVertexPropertiesEXT', 'transformFeedbackPreservesTriangleFanProvokingVertex', 'false', None),
    ],
    'VK_EXT_blend_operation_advanced': [
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendMaxColorAttachments', '1', None),
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendIndependentBlend', 'false', None),
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendNonPremultipliedSrcColor', 'false', None),
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendNonPremultipliedDstColor', 'false', None),
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendCorrelatedOverlap', 'false', None),
        PropertyRequirement('VkPhysicalDeviceBlendOperationAdvancedPropertiesEXT', 'advancedBlendAllOperations', 'false', None),
    ],
    'VK_EXT_sample_locations': [
        PropertyRequirement('VkPhysicalDeviceSampleLocationsPropertiesEXT', 'sampleLocationSampleCounts', 'VK_SAMPLE_COUNT_4_BIT', None),
        PropertyRequirement('VkPhysicalDeviceSampleLocationsPropertiesEXT', 'maxSampleLocationGridSize', '1, 1', None),
        PropertyRequirement('VkPhysicalDeviceSampleLocationsPropertiesEXT', 'sampleLocationCoordinateRange', '0.0, 0.9375', None),
        PropertyRequirement('VkPhysicalDeviceSampleLocationsPropertiesEXT', 'sampleLocationSubPixelBits', '4', None),
        PropertyRequirement('VkPhysicalDeviceSampleLocationsPropertiesEXT', 'variableSampleLocations', 'false', None),
    ],
    'VK_EXT_vertex_attribute_divisor': [
        PropertyRequirement('VkPhysicalDeviceVertexAttributeDivisorPropertiesEXT', 'maxVertexAttribDivisor', '65535', 'VkPhysicalDeviceVertexAttributeDivisorFeaturesEXT::vertexAttributeInstanceRateDivisor'),
    ],
    'VK_EXT_external_memory_host': [
        PropertyRequirement('VkPhysicalDeviceExternalMemoryHostPropertiesEXT', 'minImportedHostPointerAlignment', '65536', None),
    ],
    'VK_EXT_mesh_shader': [
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskWorkGroupTotalCount', '4194304', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskWorkGroupCount', '65535, 65535, 65535', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskWorkGroupInvocations', '128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskWorkGroupSize', '128, 128, 128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskPayloadSize', '16384', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskSharedMemorySize', '32768', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxTaskPayloadAndSharedMemorySize', '32768', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshWorkGroupTotalCount', '4194304', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshWorkGroupCount', '65535, 65535, 65535', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshWorkGroupInvocations', '128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshWorkGroupSize', '128, 128, 128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshSharedMemorySize', '28672', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshPayloadAndSharedMemorySize', '28672', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshOutputMemorySize', '32768', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshPayloadAndOutputMemorySize', '48128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshOutputComponents', '128', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshOutputVertices', '256', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshOutputPrimitives', '256', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshOutputLayers', '8', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxMeshMultiviewViewCount', '1', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'meshOutputPerVertexGranularity', '32', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'meshOutputPerPrimitiveGranularity', '32', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxPreferredMeshWorkGroupInvocations', None, None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'maxPreferredTaskWorkGroupInvocations', None, None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'prefersLocalInvocationVertexOutput', None, None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'prefersLocalInvocationPrimitiveOutput', None, None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'prefersCompactVertexOutput', None, None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesEXT', 'prefersCompactPrimitiveOutput', None, None),
    ],
    'VK_EXT_texel_buffer_alignment': [
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentPropertiesEXT', 'storageTexelBufferOffsetAlignmentBytes', None, 'VkPhysicalDeviceTexelBufferAlignmentFeaturesEXT::texelBufferAlignment'),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentPropertiesEXT', 'storageTexelBufferOffsetSingleTexelAlignment', None, 'VkPhysicalDeviceTexelBufferAlignmentFeaturesEXT::texelBufferAlignment'),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentPropertiesEXT', 'uniformTexelBufferOffsetAlignmentBytes', None, 'VkPhysicalDeviceTexelBufferAlignmentFeaturesEXT::texelBufferAlignment'),
        PropertyRequirement('VkPhysicalDeviceTexelBufferAlignmentPropertiesEXT', 'uniformTexelBufferOffsetSingleTexelAlignment', None, 'VkPhysicalDeviceTexelBufferAlignmentFeaturesEXT::texelBufferAlignment'),
    ],
    'VK_EXT_discard_rectangles': [
        PropertyRequirement('VkPhysicalDeviceDiscardRectanglePropertiesEXT', 'maxDiscardRectangles', '0', '!VK_EXT_discard_rectangles'),
        PropertyRequirement('VkPhysicalDeviceDiscardRectanglePropertiesEXT', 'maxDiscardRectangles', '4', 'VK_EXT_discard_rectangles'),
    ],
    'VK_EXT_conservative_rasterization': [
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'primitiveOverestimationSize', None, None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'maxExtraPrimitiveOverestimationSize', '0.0', None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'extraPrimitiveOverestimationSizeGranularity', '0.0', None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'primitiveUnderestimation', 'false', None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'conservativePointAndLineRasterization', 'false', None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'degenerateTrianglesRasterized', None, None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'degenerateLinesRasterized', None, None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'fullyCoveredFragmentShaderInputVariable', 'false', None),
        PropertyRequirement('VkPhysicalDeviceConservativeRasterizationPropertiesEXT', 'conservativeRasterizationPostDepthCoverage', 'false', None),
    ],

    'VK_VALVE_fragment_density_map_layered': [
        PropertyRequirement('VkPhysicalDeviceFragmentDensityMapLayeredPropertiesVALVE', 'maxFragmentDensityMapLayers', '2', 'VkPhysicalDeviceFragmentDensityMapLayeredFeaturesVALVE::fragmentDensityMapLayered'),
    ],

    # Vendor extensions
    'VK_AMD_gpa_interface': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceGpaPropertiesAMD', 'maxSqttSeBufferSize', None, None),
        PropertyRequirement('VkPhysicalDeviceGpaPropertiesAMD', 'flags', None, None),
        PropertyRequirement('VkPhysicalDeviceGpaPropertiesAMD', 'shaderEngineCount', None, None),
        PropertyRequirement('VkPhysicalDeviceGpaPropertiesAMD', 'perfBlockCount', None, None),
        PropertyRequirement('VkPhysicalDeviceGpaPropertiesAMD', 'pPerfBlocks', None, None),
        PropertyRequirement('VkPhysicalDeviceGpaProperties2AMD', 'revisionId', None, None),
    ],
    'VK_AMD_shader_core_properties': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'wavefrontSize', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'maxSgprAllocation', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'maxVgprAllocation', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'minSgprAllocation', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'minVgprAllocation', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'sgprAllocationGranularity', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'vgprAllocationGranularity', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'shaderEngineCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'shaderArraysPerEngineCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'computeUnitsPerShaderArray', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'simdPerComputeUnit', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'wavefrontsPerSimd', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'sgprsPerSimd', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesAMD', 'vgprsPerSimd', None, None),
    ],
    'VK_AMD_shader_core_properties2': [
        PropertyRequirement('VkPhysicalDeviceShaderCoreProperties2AMD', 'activeComputeUnitCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCoreProperties2AMD', 'shaderCoreFeatures', None, None),
    ],
    'VK_AMDX_shader_enqueue': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphDepth', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphShaderOutputNodes', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphShaderPayloadSize', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphShaderPayloadCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphWorkgroupCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'maxExecutionGraphWorkgroups', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderEnqueuePropertiesAMDX', 'executionGraphDispatchAddressAlignment', None, None),
    ],
    'VK_ANDROID_external_format_resolve': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceExternalFormatResolvePropertiesANDROID', 'nullColorAttachmentWithExternalFormatResolve', None, None),
        PropertyRequirement('VkPhysicalDevicePresentationPropertiesANDROID', 'sharedImage', None, None),
        PropertyRequirement('VkPhysicalDeviceExternalFormatResolvePropertiesANDROID', 'externalFormatResolveChromaOffsetX', None, None),
        PropertyRequirement('VkPhysicalDeviceExternalFormatResolvePropertiesANDROID', 'externalFormatResolveChromaOffsetY', None, None),
    ],
    'VK_ARM_performance_counters_by_region': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDevicePerformanceCountersByRegionPropertiesARM', 'maxPerRegionPerformanceCounters', None, None),
        PropertyRequirement('VkPhysicalDevicePerformanceCountersByRegionPropertiesARM', 'rowStrideAlignment', None, None),
        PropertyRequirement('VkPhysicalDevicePerformanceCountersByRegionPropertiesARM', 'performanceCounterRegionSize', None, None),
        PropertyRequirement('VkPhysicalDevicePerformanceCountersByRegionPropertiesARM', 'regionAlignment', None, None),
        PropertyRequirement('VkPhysicalDevicePerformanceCountersByRegionPropertiesARM', 'identityTransformOrder', None, None),
    ],
    'VK_ARM_render_pass_striped': [
        PropertyRequirement('VkPhysicalDeviceRenderPassStripedPropertiesARM', 'maxRenderPassStripes', '32', None),
        PropertyRequirement('VkPhysicalDeviceRenderPassStripedPropertiesARM', 'renderPassStripeGranularity', '64, 64', None),
    ],
    'VK_ARM_scheduling_controls': [
        PropertyRequirement('VkPhysicalDeviceSchedulingControlsDispatchParametersPropertiesARM', 'schedulingControlsMaxWarpsCount', None, None),
        PropertyRequirement('VkPhysicalDeviceSchedulingControlsDispatchParametersPropertiesARM', 'schedulingControlsMaxQueuedBatchesCount', None, None),
        PropertyRequirement('VkPhysicalDeviceSchedulingControlsDispatchParametersPropertiesARM', 'schedulingControlsMaxWorkGroupBatchSize', None, None),
        PropertyRequirement('VkPhysicalDeviceSchedulingControlsPropertiesARM', 'schedulingControlsFlags', None, None),
    ],
    'VK_ARM_shader_core_builtins': [
        PropertyRequirement('VkPhysicalDeviceShaderCoreBuiltinsPropertiesARM', 'shaderCoreCount', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCoreBuiltinsPropertiesARM', 'shaderWarpsPerCore', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCoreBuiltinsPropertiesARM', 'shaderCoreMask', None, None),
    ],
    'VK_ARM_shader_core_properties': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesARM', 'pixelRate', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesARM', 'texelRate', None, None),
        PropertyRequirement('VkPhysicalDeviceShaderCorePropertiesARM', 'fmaRate', None, None),
    ],
    'VK_ARM_shader_instrumentation': [
        PropertyRequirement('VkPhysicalDeviceShaderInstrumentationPropertiesARM', 'numMetrics', '1', 'VkPhysicalDeviceShaderInstrumentationFeaturesARM::shaderInstrumentation'),
        PropertyRequirement('VkPhysicalDeviceShaderInstrumentationPropertiesARM', 'perBasicBlockGranularity', 'false', 'VkPhysicalDeviceShaderInstrumentationFeaturesARM::shaderInstrumentation'),
    ],
    'VK_ARM_tensors': [
        # Unsupported
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorDimensionCount', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorElements', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerDimensionTensorElements', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorStride', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorSize', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxDescriptorSetStorageTensors', '0', '!VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerStageDescriptorSetStorageTensors', '0', '!VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),        
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorShaderAccessArrayLength', '0', '!VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorShaderAccessSize', '0', '!VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxDescriptorSetUpdateAfterBindStorageTensors', '0', '!VkPhysicalDeviceTensorFeaturesARM::descriptorBindingStorageTensorUpdateAfterBind'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerStageDescriptorUpdateAfterBindStorageTensors', '0', '!VkPhysicalDeviceTensorFeaturesARM::descriptorBindingStorageTensorUpdateAfterBind,!VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'shaderTensorSupportedStages', '0', '!VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'shaderStorageTensorArrayNonUniformIndexingNative', 'false', '!VkPhysicalDeviceTensorFeaturesARM::shaderStorageTensorArrayNonUniformIndexing'),

        # Supported
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorDimensionCount', '4', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorElements', '65536', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerDimensionTensorElements', '65536', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorStride', '65536', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorSize', '65536', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxDescriptorSetStorageTensors', '16', 'VkPhysicalDeviceTensorFeaturesARM::tensors'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerStageDescriptorSetStorageTensors', '16', 'VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),        
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorShaderAccessArrayLength', '4', 'VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxTensorShaderAccessSize', '4', 'VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxDescriptorSetUpdateAfterBindStorageTensors', '500000', 'VkPhysicalDeviceTensorFeaturesARM::descriptorBindingStorageTensorUpdateAfterBind'),        
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'maxPerStageDescriptorUpdateAfterBindStorageTensors', '500000', 'VkPhysicalDeviceTensorFeaturesARM::descriptorBindingStorageTensorUpdateAfterBind+VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'shaderTensorSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', 'VkPhysicalDeviceTensorFeaturesARM::shaderTensorAccess'),
        PropertyRequirement('VkPhysicalDeviceTensorPropertiesARM', 'shaderStorageTensorArrayNonUniformIndexingNative', 'false', '!VkPhysicalDeviceTensorFeaturesARM::shaderStorageTensorArrayNonUniformIndexing'),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferTensorPropertiesARM', 'tensorDescriptorSize', None, None),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapTensorPropertiesARM', 'tensorDescriptorSize', None, None),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapTensorPropertiesARM', 'tensorDescriptorAlignment', None, None),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferTensorPropertiesARM', 'tensorCaptureReplayDescriptorDataSize', None, None),
        PropertyRequirement('VkPhysicalDeviceDescriptorBufferTensorPropertiesARM', 'tensorViewCaptureReplayDescriptorDataSize', None, None),
        PropertyRequirement('VkPhysicalDeviceDescriptorHeapTensorPropertiesARM', 'tensorCaptureReplayOpaqueDataSize', None, None),
    ],
    'VK_HUAWEI_cluster_culling_shader': [
        PropertyRequirement('VkPhysicalDeviceClusterCullingShaderPropertiesHUAWEI', 'maxWorkGroupCount', '65536, 1, 1', None),
        PropertyRequirement('VkPhysicalDeviceClusterCullingShaderPropertiesHUAWEI', 'maxWorkGroupSize', '32, 1, 1', None),
        PropertyRequirement('VkPhysicalDeviceClusterCullingShaderPropertiesHUAWEI', 'maxOutputClusterCount', '1024', None),
        
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceClusterCullingShaderPropertiesHUAWEI', 'indirectBufferOffsetAlignment', None, None),
    ],
    'VK_HUAWEI_subpass_shading': [
        PropertyRequirement('VkPhysicalDeviceSubpassShadingPropertiesHUAWEI', 'maxSubpassShadingWorkgroupSizeAspectRatio', '0', '!VkPhysicalDeviceSubpassShadingFeaturesHUAWEI::subpassShading'),
        PropertyRequirement('VkPhysicalDeviceSubpassShadingPropertiesHUAWEI', 'maxSubpassShadingWorkgroupSizeAspectRatio', '1', 'VkPhysicalDeviceSubpassShadingFeaturesHUAWEI::subpassShading'),
    ],
    'VK_INTEL_device_info': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceInfoPropertiesINTEL', 'deviceIpVersionArch', None, None),
        PropertyRequirement('VkPhysicalDeviceInfoPropertiesINTEL', 'deviceIpVersionRelease', None, None),
        PropertyRequirement('VkPhysicalDeviceInfoPropertiesINTEL', 'deviceIpVersionRevision', None, None),
    ],
    'VK_MESA_image_alignment_control': [
        PropertyRequirement('VkPhysicalDeviceImageAlignmentControlPropertiesMESA', 'supportedImageAlignmentMask', '1', 'VkPhysicalDeviceImageAlignmentControlFeaturesMESA::imageAlignmentControl'),
    ],
    'VK_MSFT_layered_driver': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceLayeredDriverPropertiesMSFT', 'underlyingAPI', None, None),
    ],
    'VK_NVX_multiview_per_view_attributes': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceMultiviewPerViewAttributesPropertiesNVX', 'perViewPositionAllComponents', None, None),
    ],
    'VK_NV_application_driver_state': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceApplicationDriverStatePropertiesNV', 'driverStateCompatUUID', None, 'VkPhysicalDeviceApplicationDriverStateFeaturesNV::applicationDriverState'),
    ],
    'VK_NV_cluster_acceleration_structure': [
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'maxVerticesPerCluster', '256', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'maxTrianglesPerCluster', '256', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'clusterScratchByteAlignment', '256', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'clusterByteAlignment', '128', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'clusterTemplateByteAlignment', '32', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'clusterBottomLevelByteAlignment', '256', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'clusterTemplateBoundsByteAlignment', '32', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
        PropertyRequirement('VkPhysicalDeviceClusterAccelerationStructurePropertiesNV', 'maxClusterGeometryIndex', '16777215', 'VkPhysicalDeviceClusterAccelerationStructureFeaturesNV::clusterAccelerationStructure'),
    ],
    'VK_NV_cooperative_matrix': [
        PropertyRequirement('VkPhysicalDeviceCooperativeMatrixPropertiesNV', 'cooperativeMatrixSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', 'VkPhysicalDeviceCooperativeMatrixFeaturesNV::cooperativeMatrix'),
    ],
    'VK_NV_cooperative_matrix2': [
        PropertyRequirement('VkPhysicalDeviceCooperativeMatrix2PropertiesNV', 'cooperativeMatrixWorkgroupScopeMaxWorkgroupSize', 'subgroupSize * 2', 'VkPhysicalDeviceCooperativeMatrix2FeaturesNV::cooperativeMatrixWorkgroupScope'),
        PropertyRequirement('VkPhysicalDeviceCooperativeMatrix2PropertiesNV', 'cooperativeMatrixFlexibleDimensionsMaxDimension', '256', 'VkPhysicalDeviceCooperativeMatrix2FeaturesNV::cooperativeMatrixFlexibleDimensions'),
        PropertyRequirement('VkPhysicalDeviceCooperativeMatrix2PropertiesNV', 'cooperativeMatrixWorkgroupScopeReservedSharedMemory', 'maxComputeSharedMemorySize / 2', 'VkPhysicalDeviceCooperativeMatrix2FeaturesNV::cooperativeMatrixWorkgroupScope'),
    ],
    'VK_NV_cooperative_vector': [
        PropertyRequirement('VkPhysicalDeviceCooperativeVectorPropertiesNV', 'cooperativeVectorSupportedStages', 'VK_SHADER_STAGE_COMPUTE_BIT', 'VkPhysicalDeviceCooperativeVectorFeaturesNV::cooperativeVector'),
        PropertyRequirement('VkPhysicalDeviceCooperativeVectorPropertiesNV', 'maxCooperativeVectorComponents', '128', 'VkPhysicalDeviceCooperativeVectorFeaturesNV::cooperativeVector'),
        PropertyRequirement('VkPhysicalDeviceCooperativeVectorPropertiesNV', 'cooperativeVectorTrainingFloat16Accumulation', None, 'VkPhysicalDeviceCooperativeVectorFeaturesNV::cooperativeVector'),
        PropertyRequirement('VkPhysicalDeviceCooperativeVectorPropertiesNV', 'cooperativeVectorTrainingFloat32Accumulation', None, 'VkPhysicalDeviceCooperativeVectorFeaturesNV::cooperativeVector'),
    ],
    'VK_NV_cuda_kernel_launch': [
        PropertyRequirement('VkPhysicalDeviceCudaKernelLaunchPropertiesNV', 'computeCapabilityMinor', None, None),
        PropertyRequirement('VkPhysicalDeviceCudaKernelLaunchPropertiesNV', 'computeCapabilityMajor', None, None),
    ],
    'VK_NV_device_generated_commands': [
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxGraphicsShaderGroupCount', '4096', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxIndirectSequenceCount', '1048576', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxIndirectCommandsTokenCount', '16', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxIndirectCommandsStreamCount', '4096', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxIndirectCommandsTokenOffset', '2047', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'maxIndirectCommandsStreamStride', '2048', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'minSequencesCountBufferOffsetAlignment', '256', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'minSequencesIndexBufferOffsetAlignment', '256', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
        PropertyRequirement('VkPhysicalDeviceDeviceGeneratedCommandsPropertiesNV', 'minIndirectCommandsBufferOffsetAlignment', '256', 'VkPhysicalDeviceDeviceGeneratedCommandsFeaturesNV::deviceGeneratedCommands'),
    ],
    'VK_NV_displacement_micromap': [
        PropertyRequirement('VkPhysicalDeviceDisplacementMicromapPropertiesNV', 'maxDisplacementMicromapSubdivisionLevel', None, 'VkPhysicalDeviceDisplacementMicromapFeaturesNV::displacementMicromap'),
    ],
    'VK_NV_extended_sparse_address_space': [
        # Unsupported 
        PropertyRequirement('VkPhysicalDeviceExtendedSparseAddressSpacePropertiesNV', 'extendedSparseAddressSpaceSize', '0', '!VkPhysicalDeviceFeatures::sparseBinding,!VkPhysicalDeviceExtendedSparseAddressSpaceFeaturesNV::extendedSparseAddressSpace'),
        # Supported
        # TODO: The spec requires extendedSparseAddressSpaceSize >= VkPhysicalDeviceLimits::sparseAddressSpaceSize.
        # Interpreting a value that references another property ('VkPhysicalDeviceLimits::sparseAddressSpaceSize')
        # remains to be implemented, so no requirement is set for now.
        PropertyRequirement('VkPhysicalDeviceExtendedSparseAddressSpacePropertiesNV', 'extendedSparseAddressSpaceSize', None, 'VkPhysicalDeviceFeatures::sparseBinding+VkPhysicalDeviceExtendedSparseAddressSpaceFeaturesNV::extendedSparseAddressSpace'),

        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceExtendedSparseAddressSpacePropertiesNV', 'extendedSparseImageUsageFlags', None, 'VkPhysicalDeviceExtendedSparseAddressSpaceFeaturesNV::extendedSparseAddressSpace'),
        PropertyRequirement('VkPhysicalDeviceExtendedSparseAddressSpacePropertiesNV', 'extendedSparseBufferUsageFlags', None, 'VkPhysicalDeviceExtendedSparseAddressSpaceFeaturesNV::extendedSparseAddressSpace'),
    ],
    'VK_NV_external_compute_queue': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceExternalComputeQueuePropertiesNV', 'externalDataSize', None, None),
        PropertyRequirement('VkPhysicalDeviceExternalComputeQueuePropertiesNV', 'maxExternalQueues', None, None),
    ],
    'VK_NV_fragment_shading_rate_enums': [
        PropertyRequirement('VkPhysicalDeviceFragmentShadingRateEnumsPropertiesNV', 'maxFragmentShadingRateInvocationCount', 'VK_SAMPLE_COUNT_4_BIT', 'VkPhysicalDeviceFragmentShadingRateEnumsFeaturesNV::supersampleFragmentShadingRates'),
    ],
    'VK_NV_mesh_shader': [
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxDrawMeshTasksCount', '65535', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxTaskWorkGroupInvocations', '32', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxTaskWorkGroupSize', '32, 1, 1', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxTaskTotalMemorySize', '16384', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxTaskOutputCount', '65535', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshWorkGroupInvocations', '32', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshWorkGroupSize', '32, 1, 1', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshTotalMemorySize', '16384', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshOutputVertices', '256', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshOutputPrimitives', '256', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'maxMeshMultiviewViewCount', '1', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'meshOutputPerVertexGranularity', '1', None),
        PropertyRequirement('VkPhysicalDeviceMeshShaderPropertiesNV', 'meshOutputPerPrimitiveGranularity', '1', None),
    ],
    'VK_NV_optical_flow': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'supportedOutputGridSizes', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'supportedHintGridSizes', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'hintSupported', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'costSupported', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'bidirectionalFlowSupported', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'globalFlowSupported', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'minWidth', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'minHeight', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'maxWidth', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'maxHeight', None, None),
        PropertyRequirement('VkPhysicalDeviceOpticalFlowPropertiesNV', 'maxNumRegionsOfInterest', None, None),
    ],
    'VK_NV_partitioned_acceleration_structure': [
        PropertyRequirement('VkPhysicalDevicePartitionedAccelerationStructurePropertiesNV', 'maxPartitionCount', '16777215', 'VkPhysicalDevicePartitionedAccelerationStructureFeaturesNV::partitionedAccelerationStructure'),
    ],
    'VK_NV_push_constant_bank': [
        PropertyRequirement('VkPhysicalDevicePushConstantBankPropertiesNV', 'maxGraphicsPushConstantBanks', None, 'VkPhysicalDevicePushConstantBankFeaturesNV::pushConstantBank'),
        PropertyRequirement('VkPhysicalDevicePushConstantBankPropertiesNV', 'maxComputePushConstantBanks', None, 'VkPhysicalDevicePushConstantBankFeaturesNV::pushConstantBank'),
        PropertyRequirement('VkPhysicalDevicePushConstantBankPropertiesNV', 'maxGraphicsPushDataBanks', None, 'VkPhysicalDevicePushConstantBankFeaturesNV::pushConstantBank'),
        PropertyRequirement('VkPhysicalDevicePushConstantBankPropertiesNV', 'maxComputePushDataBanks', None, 'VkPhysicalDevicePushConstantBankFeaturesNV::pushConstantBank'),
    ],
    'VK_NV_ray_tracing': [
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'shaderGroupHandleSize', '16', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxRecursionDepth', '31', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxShaderGroupStride', '4096', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'shaderGroupBaseAlignment', '64', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxGeometryCount', '16777215', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxInstanceCount', '16777215', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxTriangleCount', '536870911', None),
        PropertyRequirement('VkPhysicalDeviceRayTracingPropertiesNV', 'maxDescriptorSetAccelerationStructures', '16', None),
    ],
    'VK_NV_ray_tracing_invocation_reorder': [
        # Implementation-dependent
        PropertyRequirement('VkPhysicalDeviceRayTracingInvocationReorderPropertiesNV', 'rayTracingInvocationReorderReorderingHint', None, 'VkPhysicalDeviceRayTracingInvocationReorderFeaturesNV::rayTracingInvocationReorder'),
    ],
    'VK_NV_shader_sm_builtins': [
        PropertyRequirement('VkPhysicalDeviceShaderSMBuiltinsPropertiesNV', 'shaderSMCount', None, 'VkPhysicalDeviceShaderSMBuiltinsFeaturesNV::shaderSMBuiltins'),
        PropertyRequirement('VkPhysicalDeviceShaderSMBuiltinsPropertiesNV', 'shaderWarpsPerSM', None, 'VkPhysicalDeviceShaderSMBuiltinsFeaturesNV::shaderSMBuiltins'),
    ],
    'VK_NV_shading_rate_image': [
        PropertyRequirement('VkPhysicalDeviceShadingRateImagePropertiesNV', 'shadingRatePaletteSize', None, 'VkPhysicalDeviceShadingRateImageFeaturesNV::shadingRateImage'),
        PropertyRequirement('VkPhysicalDeviceShadingRateImagePropertiesNV', 'shadingRateMaxCoarseSamples', None, 'VkPhysicalDeviceShadingRateImageFeaturesNV::shadingRateCoarseSampleOrder'),
        PropertyRequirement('VkPhysicalDeviceShadingRateImagePropertiesNV', 'shadingRateTexelSize', None, 'VkPhysicalDeviceShadingRateImageFeaturesNV::shadingRateImage'),
    ],
    'VK_OHOS_surface': [
        PropertyRequirement('VkPhysicalDevicePresentationPropertiesOHOS', 'sharedImage', 'false', None),
    ],
    'VK_QCOM_image_processing': [
        PropertyRequirement('VkPhysicalDeviceImageProcessingPropertiesQCOM', 'maxWeightFilterPhases', '1024', 'VkPhysicalDeviceImageProcessingFeaturesQCOM::textureSampleWeighted'),
        PropertyRequirement('VkPhysicalDeviceImageProcessingPropertiesQCOM', 'maxWeightFilterDimension', '64, 64', 'VkPhysicalDeviceImageProcessingFeaturesQCOM::textureSampleWeighted'),
        PropertyRequirement('VkPhysicalDeviceImageProcessingPropertiesQCOM', 'maxBlockMatchRegion', '64, 64', 'VkPhysicalDeviceImageProcessingFeaturesQCOM::textureBlockMatch'),
        PropertyRequirement('VkPhysicalDeviceImageProcessingPropertiesQCOM', 'maxBoxFilterBlockSize', '64, 64', 'VkPhysicalDeviceImageProcessingFeaturesQCOM::textureBoxFilter'),
    ],
    'VK_QCOM_image_processing2': [
        PropertyRequirement('VkPhysicalDeviceImageProcessing2PropertiesQCOM', 'maxBlockMatchWindow', None, 'VkPhysicalDeviceImageProcessing2FeaturesQCOM::textureBlockMatch2'),
    ],
    'VK_QCOM_queue_perf_hint': [
        PropertyRequirement('VkPhysicalDeviceQueuePerfHintPropertiesQCOM', 'supportedQueues', 'VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT', 'VkPhysicalDeviceQueuePerfHintFeaturesQCOM::queuePerfHint'),
    ],
    'VK_QCOM_shader_multiple_wait_queues': [
        PropertyRequirement('VkPhysicalDeviceShaderMultipleWaitQueuesPropertiesQCOM', 'maxShaderWaitQueues', '2', 'VkPhysicalDeviceShaderMultipleWaitQueuesFeaturesQCOM::shaderMultipleWaitQueues'),
    ],
    'VK_QCOM_tile_memory_heap': [
        PropertyRequirement('VkPhysicalDeviceTileMemoryHeapPropertiesQCOM', 'queueSubmitBoundary', None, 'VkPhysicalDeviceTileMemoryHeapFeaturesQCOM::tileMemoryHeap'),
        PropertyRequirement('VkPhysicalDeviceTileMemoryHeapPropertiesQCOM', 'tileBufferTransfers', None, 'VkPhysicalDeviceTileMemoryHeapFeaturesQCOM::tileMemoryHeap'),
    ],
    'VK_QCOM_tile_shading': [
        PropertyRequirement('VkPhysicalDeviceTileShadingPropertiesQCOM', 'maxApronSize', '1', 'VkPhysicalDeviceTileShadingFeaturesQCOM::tileShadingApron'),
        PropertyRequirement('VkPhysicalDeviceTileShadingPropertiesQCOM', 'preferNonCoherent', None, 'VkPhysicalDeviceTileShadingFeaturesQCOM::tileShading'),
        PropertyRequirement('VkPhysicalDeviceTileShadingPropertiesQCOM', 'tileGranularity', None, 'VkPhysicalDeviceTileShadingFeaturesQCOM::tileShading'),
        PropertyRequirement('VkPhysicalDeviceTileShadingPropertiesQCOM', 'maxTileShadingRate', '8, 8', 'VkPhysicalDeviceTileShadingFeaturesQCOM::tileShadingDispatchTile'),
    ],
    'VK_VALVE_buffer_device_address_allocation_alignment': [
        PropertyRequirement('VkPhysicalDeviceBufferDeviceAddressAllocationAlignmentPropertiesVALVE', 'maxBufferDeviceAddressAllocationAlignment', '65536', 'VkPhysicalDeviceBufferDeviceAddressAllocationAlignmentFeaturesVALVE::bufferDeviceAddressAllocationAlignment'),
    ],
}

# The format features required by the Vulkan specification "Required Format Support" section, by Vulkan version.
# Each requirement lists the complete set of flags a format member requires since this Vulkan version: the
# requirements of a Vulkan version are the union of the flags of all the Vulkan versions up to it. A requirement
# with no flag states that the specification requires no feature for this format member.
# The requirements only cover the formats every implementation of a Vulkan version supports, the formats
# required depending on a feature or an extension are not listed yet.
DEFAULT_CORE_FORMAT_REQUIREMENTS: dict[str, list[FormatRequirement]] = {
    'VK_VERSION_1_0': [
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT'), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT'), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R32G32B32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_ATOMIC_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_ATOMIC_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
    ],
    'VK_VERSION_1_1': [
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A1R5G5B5_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_SRGB_PACK32', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A8B8G8R8_UNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_B4G4R4A4_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_SRGB', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_B8G8R8A8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_DEPTH_STENCIL_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_D16_UNORM', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_D32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_E5B9G9R9_UFLOAT_PACK32', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32B32A32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32G32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_ATOMIC_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_ATOMIC_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R32_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R5G6B5_UNORM_PACK16', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_SRGB', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8B8A8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_STORAGE_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
    ],
    'VK_VERSION_1_4': [
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UINT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_A2B10G10R10_UNORM_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_B10G11R11_UFLOAT_PACK32', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_G8_B8R8_2PLANE_420_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_G8_B8R8_2PLANE_420_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT', 'VK_FORMAT_FEATURE_COSITED_CHROMA_SAMPLES_BIT'), None),
        FormatRequirement('VK_FORMAT_G8_B8R8_2PLANE_420_UNORM', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_G8_B8_R8_3PLANE_420_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_G8_B8_R8_3PLANE_420_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT', 'VK_FORMAT_FEATURE_COSITED_CHROMA_SAMPLES_BIT'), None),
        FormatRequirement('VK_FORMAT_G8_B8_R8_3PLANE_420_UNORM', 'VkFormatProperties', 'bufferFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16B16A16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16G16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SFLOAT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT',), None),
        FormatRequirement('VK_FORMAT_R16_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT',), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8G8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_SNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UINT', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'linearTilingFeatures', (), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'optimalTilingFeatures', ('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', 'VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT', 'VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT', 'VK_FORMAT_FEATURE_BLIT_SRC_BIT', 'VK_FORMAT_FEATURE_BLIT_DST_BIT', 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT', 'VK_FORMAT_FEATURE_TRANSFER_SRC_BIT', 'VK_FORMAT_FEATURE_TRANSFER_DST_BIT'), None),
        FormatRequirement('VK_FORMAT_R8_UNORM', 'VkFormatProperties', 'bufferFeatures', ('VK_FORMAT_FEATURE_UNIFORM_TEXEL_BUFFER_BIT', 'VK_FORMAT_FEATURE_VERTEX_BUFFER_BIT'), None),
    ],
}

# The format features required by the Vulkan specification for the extensions, by extension name
DEFAULT_EXTENSION_FORMAT_REQUIREMENTS: dict[str, list[FormatRequirement]] = {
}