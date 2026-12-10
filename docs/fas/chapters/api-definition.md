[← 8. Data Classification](data-classification.md) | [↑ Back to the specification](../open_silicon_firmware_interface_openSFI_specification.md#9-api-definition) | [10. openSFI Execution Model and Boot Flow →](opensfi-execution-model-and-boot-flow.md)

# 9. API Definition

The openSFI interface defines two core APIs to separate early boot-time
silicon initialization from post-boot lifecycle operations.

The openSFI interface implementation is a responsibility of the silicon
vendors via a **Vendor Adaptation Layer (VAL) Library** (or simply
**VAL** or **VAL Library**), a Library conforming to this API contract.
For a detailed explanation of the VAL concept, and implementation
formats, see **[Appendix E - Abstraction Layer (Defined Interface
Spec)](appendix-e-abstraction-layer.md#appendix-e---abstraction-layer-defined-interface-spec).**

## 9.1. InitializeSilicon()

This API is the entry point for silicon initialization during platform
boot stages.

**Prototype:**

```c
SFIStatus
InitializeSilicon (
  void      *SFIInput,
  void      *SFIOutput,
  uint32_t  InitStageID
  );
```

**Arguments:**

|  |  |
|:---|:---|
| SFIInput | Pointer to a contiguous InitStageID specific silicon configuration input structure |
| SFIOutput | Pointer to a contiguous InitStageID specific structure with return data, diagnostics data or handoff buffer |
| InitStageID | Enum indicating the silicon initialization phase |

**Return Value(s):**

- SFIStatus

|          |                             |
|:---------|:----------------------------|
| zero     | Success                     |
| non-zero | Error (error codes **TBD**) |

## 9.2. ExecutePostSiliconInitOp()

This API is used for executing operations on silicon
post-initialization.

**Prototype:**

```c
SFIStatus
ExecutePostSiliconInitOp (
  void      *SFIInput,
  void      *SFIOutput,
  uint32_t  PostInitOpsID
  );
```

**Arguments:**

|  |  |
|:---|:---|
| SFIInput | Pointer to a contiguous PostInitOpsID specific input structure |
| SFIOutput | Pointer to a contiguous PostInitOpsID specific output structure with return status, diags data or handoff buffer |
| RuntimeOpsID | Enum defining the type of lifecycle action (e.g. telemetry, reconfiguration) |

**Returns Value(s):**

- SFIStatus

|          |                             |
|:---------|:----------------------------|
| 0        | Success                     |
| non-zero | Error (error codes **TBD**) |

The separation of initialization and runtime APIs improves clarity,
composability, and vendor adoption. Implementations may expose both or a
subset based on silicon capabilities.

Notes:

- **Scope Clarification for ExecutePostSiliconInitOp()**

The definition and intended scope of ExecutePostSiliconInitOp() are
not yet finalized in v0.5. It remains under discussion whether this
operation is meant to service silicon bound runtime services during OS
runtime, or to target a transitional phase after silicon
initialization completes but before OS handoff, or both. This
ambiguity is expected to be resolved in v0.5+, along with a more
definitive API contract.

## 9.3. HostFWMain()

This API defines the signature for the host firmware main entry point
to be called following the Vendor-Owned Early
Initialization stage. This API is
defined by openSFI, but implementation is left to host firmware.

**Prototype:**

```c
void
HostFWMain (
  void  *SFIMemData
  );
```

**Arguments:**

|  |  |
|:---|----|
| SFIMemData | Pointer to a structure containing a description of the early (temporary) memory map. |

**Return Value(s):**

- None

## 9.4. Library Model, State, and Ownership

openSFI APIs are intended to be consumed as statically linked libraries
integrated into the host firmware image. From the perspective of the
host firmware, the openSFI API surface is defined to be stateless.

Silicon implementations shall not rely on persistent internal state
across API invocations, unless such state is explicitly represented in
openSFI-defined data structures exchanged with the host firmware.

All openSFI-defined input and output data structures are caller-owned:

- The host firmware is responsible for allocating, owning, and
  maintaining the lifetime of all openSFI data structures.

- Silicon firmware may read and update structures passed by reference
  during an invocation.

- Silicon firmware shall not assume ownership of these structures and
  shall not retain hidden state across invocations.

All openSFI APIs use pointer-based calling conventions. Unless
explicitly stated otherwise, structure arguments passed to openSFI APIs
shall be pointers, and callers shall pass the address of the structure
(e.g., using the & operator in C).

This model ensures that platform state is explicit, inspectable, and
portable, and prevents the introduction of implicit or opaque state
within silicon implementations.

## 9.5. Firmware Handoff Transfer List

Some openSFI APIs use a Firmware Handoff Transfer List as a container to hold a list of variable length input and output data structures. The Firmware Handle Transfer List and standard Transfer Entries are defined in the Firmware Handoff Specification (1. Introduction — Firmware Handoff 2.0 documentation ).

Such usage is noted for the parameters which use it. openSFI behaves as described in the Firmware Handoff Specification, except as noted in this section:

- All Transfer Entries which are specific to a SoC-family must lie within the range 0x2000 - 0x2fff.

- All Transfer Entries which are specific to the openSFI specification must lie within the range 0x1000-0x1fff and must be recorded in this specification.

- Transfer Entries may be modified, removed or added by the host firmware between openSFI phases.

The following sections describe Firmware Handoff Transfer Entries which are unique to the openSFI specification. All openSFI-defined Transfer Entries in this specification have tag_ids which are in the range reserved for the openSFI specification.

Most records in the Transfer Entry list will be defined from other industry specifications (such as DMTF or UEFI). For those, the openSFI specification will refer to those specifications with record inclusion in the appendix for ease of reference. Firmware shall be written in accordance with the industry specification.

### 9.5.1. XFERLIST_SMBIOS_RECORD

TBD

### 9.5.2. XFERLIST_BOOT_MODE

The Boot Mode is defined in the UEFI PI Specification. This entry type encapsulates the boot mode, of which there must be no more than one in the Firmware Handoff Transfer List. The Boot Mode indicates the purpose for which power was applied to the platform. The Boot Mode enumerated values are described in the UEFI Platform Initialization specification. For more information on Boot Mode usage, see Appendix G.2

| Field     | Size (bytes) | Offset (bytes) | Description |
|:----------|:-------------|:---------------|:------------|
| tag_id    | 0x3          | 0x0            | The tag_id field must be set to 0x1001. |
| hdr_size  | 0x1          | 0x3            | The size of this entry header in bytes must be set to 8. |
| data_size | 0x4          | 0x4            | The size of the boot mode in bytes must be set to 4. |
| boot_mode | 0x04         | hdr_size       | Enumerated value that indicates the current platform boot mode. |

### 9.5.3. XFERLIST_LOG

This entry type holds one portion of the event log. The event log is created in sections. When one transfer list entry becomes full, a new transfer list entry is created. The event log is cleared after a platform reset.

Each transfer entry has an instance identifier which indicates its order in the boot process. When a new event log transfer entry is created, this number is incremented and placed in the instance field. The event_log buffer is initialized to all zeroes. New event log entries are UTF-8 strings that are appended to the event_log string. If there is no space for the event log entry, then a new event log transfer entry is created. The size of a new transfer entry is implementation specific but must be larger than the size of the header.

| Field     | Size (bytes)    | Offset (bytes) | Description |
|:----------|:----------------|:---------------|:------------|
| tag_id    | 0x3             | 0x0            | The tag_id field must be set to 0x1002. |
| hdr_size  | 0x1             | 0x3            | The size of this entry header in bytes must be set to 8. |
| data_size | 0x4             | 0x4            | The size of the event log in bytes + sizeof(instance) |
| instance  | 0x4             | hdr_size       | Indicates the relative order of the transfer entry event log buffers, starting with 0. New event log entries must be added to the event log transfer entry with the highest value. |
| event_log | data_size - 0x4 | hdr_size + 0x4 | Holds a null-terminated UTF-8 encoded string. New event log entries are appended to the end of the UTF-8 encoded string. This buffer must be initialized to all zeroes upon allocation. |

---

[← 8. Data Classification](data-classification.md) | [↑ Back to the specification](../open_silicon_firmware_interface_openSFI_specification.md#9-api-definition) | [10. openSFI Execution Model and Boot Flow →](opensfi-execution-model-and-boot-flow.md)
