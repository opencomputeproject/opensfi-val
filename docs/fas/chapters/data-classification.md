[← 7. SoC Support Determination and Enforcement](soc-support-determination-and-enforcement.md) | [↑ Back to the specification](../open_silicon_firmware_interface_openSFI_specification.md#8-data-classification) | [9. API Definition →](api-definition.md)

# 8. Data Classification

openSFI data records and configuration structures are categorized into three distinct classifications based on their necessity and scope during platform initialization:

**Required Data**

- Mandatory for silicon bring-up and core initialization.

- Represents essential data required across all compliant implementations.

**Conditional Data**

- Required conditionally based on specific feature presence or hardware capabilities.

- If feature support is absent or not enabled on the system, no data record is required.

**Vendor-Specific Data**

- Custom or proprietary data defined by individual silicon vendors rather than openSFI.

- Must not be required for standard silicon operation or core bring-up.

- Serves as a blob or payload passed through to host firmware or the operating system.

---

[← 7. SoC Support Determination and Enforcement](soc-support-determination-and-enforcement.md) | [↑ Back to the specification](../open_silicon_firmware_interface_openSFI_specification.md#8-data-classification) | [9. API Definition →](api-definition.md)
