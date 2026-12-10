# InitializeSilicon: Per Stage Input/Output Argument Definitions

## Table of Contents

- [Scope](#scope)
- [Control Flow](#control-flow)
- [PEP](#pep)
- [SFI_STAGE_GET_SYS_RSC_MAP](#sfi_stage_get_sys_rsc_map)
- [SFI_STAGE_SI_RECONFIG](#sfi_stage_si_reconfig)
- [SFI_STAGE_RESET_REQUEST](#sfi_stage_reset_request)
- [SFI_STAGE_FINAL_SYS_RSC_MAP](#sfi_stage_final_sys_rsc_map)
- [SFI_STAGE_PREPARE_FOR_OS_HANDOFF](#sfi_stage_prepare_for_os_handoff)
- [SFI_STAGE_EXIT_HOST_FW](#sfi_stage_exit_host_fw)

## Scope

The OpenSFI interface is built around the `InitializeSilicon()` function.

```c
SFIStatus InitializeSilicon (
  void *SFIInput, void *SFIOutput, uint32_t 	InitStageID
);
```

Host Firmware initializes silicon by repeatedly calling `InitializeSilicon` with different `InitStageID` values.

`SFIInput` and `SFIOutput` parameters of `InitializeSilicon()` are pointers to a [Firmware Handoff Transfer List (FHTL)](https://firmwarehandoff.github.io/firmware_handoff/main/transfer_list.html).

[Firmware Handoff Transfer List (FHTL)](https://firmwarehandoff.github.io/firmware_handoff/main/transfer_list.html) is a collection of [Transfer Entries (TE)](https://firmwarehandoff.github.io/firmware_handoff/main/transfer_list.html#tl-entry-header). 

*The scope of this document is to define structure of the `SFIInput` and `SFIOutput` transfer lists for each initialization stage (for each `InitStageID` value).*

The document expresses `SFIInput` and `SFIOutput` content in terms of the following entry types:

- [`XFERLIST_ACPI_AGGR`](https://firmwarehandoff.github.io/firmware_handoff/main/transfer_list.html#acpi-table-aggregate-entry-layout-xferlist-acpi-aggr) — a sequence of complete ACPI tables
- `XFERLIST_SMBIOS_AGGR` — a sequence of complete SMBIOS structures (*proposed for addition to the Firmware Handoff Specification*)
- `XFERLIST_UPCI_AGGR` — a sequence of UPCI records (*proposed for addition to the Firmware Handoff Specification*). Each UPCI record starts with the UPCI record header containing record type and length. The specific format of the header is outside the scope of this document.

The interface is **data-only**: no entry or record contains a callback, function pointer, or other executable reference.

Each entry is a *compound* entry: it aggregates multiple elements of one kind.

## Control Flow

```mermaid
flowchart TD
  PEP(["Pre-Host FW Execution Phase (PEP)"])
  subgraph HostFWMain
    SFI_STAGE_GET_SYS_RSC_MAP["InitializeSilicon(SFI_STAGE_GET_SYS_RSC_MAP)"]
    SFI_STAGE_SI_RECONFIG["InitializeSilicon(SFI_STAGE_SI_RECONFIG)"]
    SFI_STAGE_RESET_REQUEST["InitializeSilicon(SFI_STAGE_RESET_REQUEST)"]
    SFI_STAGE_FINAL_SYS_RSC_MAP["InitializeSilicon(SFI_STAGE_FINAL_SYS_RSC_MAP)"]
    SFI_STAGE_PREPARE_FOR_OS_HANDOFF["InitializeSilicon(SFI_STAGE_PREPARE_FOR_OS_HANDOFF)"]
    SFI_STAGE_EXIT_HOST_FW["InitializeSilicon(SFI_STAGE_EXIT_HOST_FW)"]
    UpdateConfig@{ shape: braces, label: "Change Configuration" }
    Reset@{ shape: braces, label: "System Reset" }
  end
  PSP(["Post Silicon-Init Phase (PSP)"])
  
  PEP --> HostFWMain
  SFI_STAGE_GET_SYS_RSC_MAP --> SFI_STAGE_SI_RECONFIG
  SFI_STAGE_SI_RECONFIG -- Changes applied --> SFI_STAGE_FINAL_SYS_RSC_MAP
  SFI_STAGE_SI_RECONFIG -- Can't apply --> UpdateConfig --> SFI_STAGE_SI_RECONFIG
  SFI_STAGE_SI_RECONFIG -- Reset required --> SFI_STAGE_RESET_REQUEST -.-> Reset -.-> PEP
  SFI_STAGE_FINAL_SYS_RSC_MAP --> SFI_STAGE_PREPARE_FOR_OS_HANDOFF --> SFI_STAGE_EXIT_HOST_FW
  SFI_STAGE_EXIT_HOST_FW --> PSP
```

## PEP

### Input

This section lists host FW configuration that needs to be accessible during PEP execution

#### Previous Platform Configuration

**Required:** when platform reset occurred as a result of the `InitializeSilicon(SFI_STAGE_RESET_REQUEST)` call.

**Conditional:** to support faster boot time

#### Memory Configuration

##### DIMM SPD Data

Host FW needs to make SPD data available either indirectly, by describing SPD access mechanism, or directly, by exposing SPD image. The following sample data structures can be used.

###### DIMM SPD Access

Enables the silicon to read each DIMM's SPD over a management (sideband) bus. This record is required when the platform exposes DIMM SPD over a sideband bus and no SPD Data record is supplied for the same devices.

```c
typedef struct {
    // index the silicon resolves to its own on-SoC sideband controller
    uint8_t  LogicalBusID;
    // SFIDIMMSPDBusType: sideband bus family used to reach the SPD
    uint8_t  BusType;
    uint8_t  Channel;        // memory channel the DIMM is attached to
    uint8_t  Slot;           // DIMM slot identifier within the channel
    uint16_t TargetAddress;  // bus-specific device address
    uint8_t  Reserved[2];    // MUST be zero
} SFIDIMMSPDAccessEntry;

typedef struct {
    UPCIRecord            Record;
    uint32_t              EntryCount;  // number of elements in Entries[]
    uint32_t              Reserved;    // MUST be zero
    // EntryCount elements, one per DIMM
    SFIDIMMSPDAccessEntry Entries[];
} SFIDIMMSPDAccess;

// SFIDIMMSPDBusType — sideband bus used for SPD access
typedef enum {
    BUS_TYPE_SMBUS = 0,
    BUS_TYPE_I2C   = 1,
    BUS_TYPE_I3C   = 2
} SFIDIMMSPDBusType;
```

`LogicalBusID` is an opaque index whose specific values are defined by the silicon (SoC) specification. The board populates each DIMM entry with the value that identifies the bus its SPD is wired to, and the silicon resolves that value to the corresponding physical controller. This lets a platform with several sideband buses direct each SPD access to the correct one without exposing any SoC-internal addressing.

The record intentionally does not describe how to reach the controller; it is defined on the assumption that the silicon already knows how to access its own sideband controllers.

###### SPD Data

Carries a verbatim JEDEC SPD image for a memory device. The record is required for SPD-less platforms.

```c
typedef struct {
    UPCIRecord Record;
    uint8_t    Channel;      // memory channel the device is attached to
    uint8_t    Slot;         // DIMM slot identifier within the channel
    // verbatim JEDEC SPD image (opaque); length from record length
    uint8_t    SPDBytes[];
} SFISPDData;
```

The image length is recoverable from the record length (and also from the SPD's own size byte). The record intentionally carries no separate fields for the DDR generation or SPD revision; the silicon reads these directly from the SPD image contents (JEDEC key/type, revision, and size bytes).

Each `SFISPDData` record describes a single device, identified by its `Channel` and `Slot`. A platform with multiple DIMMs supplies one `SFISPDData` record per device; the records appear as separate UPCI records within `XFERLIST_UPCI_AGGR`, and the silicon collects them by walking the record sequence

##### Memory Configuration Policy

Conditional host-selected policy, honored only where the platform is capable. When the record or a field is absent, the silicon applies its default.

```c
typedef struct {
    UPCIRecord Record;
    // SFITrainingHint: how the silicon should approach DRAM training
    uint8_t    TrainingHint;
    // SFIECCPolicy: requested ECC behavior where supported
    uint8_t    ECCPolicy;
    uint8_t    Reserved[6];  // MUST be zero
} SFIMemConfigPolicy;

// SFITrainingHint
typedef enum {
    // silicon default
    TRAINING_HINT_DEFAULT = 0,
    // force full training; ignore any saved data
    TRAINING_HINT_FULL = 1,
    // prefer the faster training mode if several exist
    TRAINING_HINT_FAST = 2,
    // restore from the supplied Training Data record
    TRAINING_HINT_USE_SAVED_TRAINING = 3,
    // Memory Overwrite Request
    TRAINING_HINT_MOR = 4
} SFITrainingHint;

// SFIECCPolicy
typedef enum {
    ECC_POLICY_DEFAULT = 0,
    ECC_POLICY_ENABLE  = 1,
    ECC_POLICY_DISABLE = 2,
} SFIECCPolicy;
```

##### DIMM Training Data

The Training Data record is a standard record type whose payload is an opaque, silicon-defined blob. Because the record type is standardized, host firmware can identify, persist, and round-trip it without vendor-specific knowledge; the payload remains vendor-opaque.

```c
typedef struct {
    UPCIRecord Record;  // UPCI record header
    // opaque silicon-defined calibration data; length from record length
    uint8_t    CalibrationBlob[];
} SFITrainingData;
```

On input, as PEP platform information, this record is required when `TrainingHint = TRAINING_HINT_USE_SAVED_TRAINING`. Its presence permits the silicon to skip training after validating the blob. The silicon must fall back to full training when the blob is absent, invalid, or when `TrainingHint` is `TRAINING_HINT_FULL`.

### Output (HostFWMain Input)

#### Initial Memory Map

#### DIMM Training Data

## SFI_STAGE_GET_SYS_RSC_MAP

### Platform state

- Memory is available
- SoC is minimally configured to enable PCI bus enumeration by the host FW

### Input

None

### Output

#### System Address Map

System address map is a sequence of ACPI Spec. defined Address Space descriptors. There are descriptors for every  resource type.

- [Word Address Space Descriptor](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#word-address-space-descriptor) 
- [DWord Address Space Descriptor](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#dword-address-space-descriptor)
- [QWord Address Space Descriptor](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#qword-address-space-descriptor)
- [Extended Address Space Descriptor](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#extended-address-space-descriptor)

Descriptors content should follow the rules defined in [ACPI spec section 6.4.3.5](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#address-space-resource-descriptors).

Descriptors Block must be terminated by the End Tag defined in [ACPI spec section 6.4.2.9](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#end-tag).

For SoC reserved I/O and Memory Ranges an Extended Address Space Descriptor mast be used with "Resource type specific flag" and _ATT fields set accordingly.

Following an example of using mixed set of descriptors to report address space and reserved memory and I/O used by SoC: 

```c
typedef struct {
    UPCIRecord Record;
    QWordAsd    Dsc1;
    DWordAsd   	Dsc2;
    ExtAsd		Dsc3;
     ...............
    EndTag	    Terminator;
} SFISystemAddressMap;
```
#### Root Bridge Configuration

```c
typedef struct {
    uint16_t RootBridgeId;    // Root bridge ID
    uint16_t Segment;         // PCI segment group number
    uint8_t  StartBus;        // first bus decoded by the bridge
    uint8_t  EndBus;          // last bus decoded by the bridge
    uint16_t Flags;           // SFIRootBridgeFlags
    uint64_t ConfigSpace;     // Host address of the PCI-E configuration space
} SFIRootBridgeEntry;

// Root Brdige Flags
// TBD

typedef struct {
    UPCIRecord Record;
    uint32_t   EntryCount;  // number of elements in Entries[]
    uint32_t   Reserved;    // MUST be zero
    // EntryCount elements, one per region
    SFIRootBridgeEntry Entries[];
} SFIRootBridgeConfiguration;
```

PCI Root Bridge Configuration is not expressed by means of ACPI MCFG Table because the latter lacks root bridge ID, which is required to identify specific root bridge instance during the `SFI_STAGE_SI_RECONFIG` stage.

#### GPIO Configuration Record

The following is a proposed OpenSFI envelope, not an ACPI descriptor. One record contains a descriptor block owned by one ACPI device. Multiple records may be supplied. The owner identifies the controller that defines a Pin Group, or the consumer of a GPIO connection.

```c
typedef struct {
    UPCIRecord Record;
    uint16_t OwnerPathLength;  // Bytes including terminating NUL
    uint16_t Reserved;         // Must be zero
    uint8_t Data[];            // OwnerPath followed by descriptor block
} SFIGpioConfiguration;
```

This declaration is schematic: serialize the payload immediately after the UPCI header, without C padding. The two 16-bit payload fields are little-endian. `OwnerPath` is a NUL-terminated, fully qualified ACPI namespace path, followed immediately by the descriptor block. The UPCI record length bounds the payload. The block contains a sequence of the descriptors below and terminates with an ACPI End Tag.

Resource-source names in this profile are fully qualified. The platform and silicon must agree on how paths and provider-relative pin numbers identify controllers and pads. This mapping must be available in PEP even if an ACPI namespace has not yet been instantiated; AML execution is not required.

#### ACPI Resource Descriptors

| Identifier | Descriptor                                                   | ASL macro                       | Use                                            |
| ---------- | ------------------------------------------------------------ | ------------------------------- | ---------------------------------------------- |
| `0x8C`     | [GPIO Connection](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#gpio-connection-descriptor) | `GpioIo`, `GpioInt`             | GPIO I/O or interrupt connection               |
| `0x8D`     | [Pin Function](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#pin-function-descriptor) | `PinFunction`                   | Pin function selection                         |
| `0x8F`     | [Pin Configuration](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#pin-configuration-descriptor) | `PinConfig`                     | One configuration property for a pin list      |
| `0x90`     | [Pin Group](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#pin-group-descriptor) | `PinGroup`                      | Labeled pin list owned by a controller         |
| `0x91`     | [Pin Group Function](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#pin-group-function-descriptor) | `PinGroupFunction`              | Function selection for a labeled group         |
| `0x92`     | [Pin Group Configuration](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#pin-group-configuration-descriptor) | `PinGroupConfig`                | One configuration property for a labeled group |
| `0x89`     | [Extended Interrupt](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#extended-interrupt-descriptor) | `Interrupt`                     | System interrupt resource                      |
| `0x79`     | [End Tag](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#end-tag) | Generated by `ResourceTemplate` | Terminates the descriptor block                |

### Data structures for GPIO

The declarations represent the fixed prefixes of the ACPI tables. `Length` is the number of bytes after the three-byte large-resource header; the total descriptor length is `3 + Length`. The trailing pin tables, strings and vendor data are variable length and are not part of `sizeof` the fixed prefixes.

These illustrative declarations use `#pragma pack(push, 1)`. They are self-contained examples, not additions to that header. Multi-byte wire values are little-endian and may be unaligned: validate bounds and decode bytes explicitly rather than casting an arbitrary buffer to a C structure. ASL names beginning with underscore and uppercase are reserved C identifiers; portable production code should add a project prefix while preserving the descriptor layout.

```c
#include <stdint.h>

#pragma pack(push, 1)
typedef struct _ASLRF_L_HDR {
    union {
        uint8_t		HDR;
        struct {
            uint8_t		Name    : 7;
            uint8_t		Type    : 1;
        };
    };
    uint16_t		Length;
} ASLR_LargeHeader;

// ACPI table 6.54: GpioInt / GpioIo
typedef struct {
    ASLR_LargeHeader Header;                   // 0: Tag = 0x8C
    uint8_t          RevisionId;               // 3: 1
    uint8_t          ConnectionType;           // 4: 0 interrupt, 1 I/O
    uint16_t         GeneralFlags;             // 5
    uint16_t         InterruptAndIoFlags;      // 7
    uint8_t          _PPI;                     // 9: pin pull configuration
    uint16_t         _DRS;                     // 10: 0.01 mA units
    uint16_t         _DBT;                     // 12: 0.01 ms units
    uint16_t         PinTableOffset;           // 14
    uint8_t          ResourceSourceIndex;      // 16: reserved, zero
    uint16_t         ResourceSourceNameOffset; // 17
    uint16_t         VendorDataOffset;         // 19
    uint16_t         VendorDataLength;         // 21
} ASLR_GpioConnection;

// ACPI table 6.60: PinFunction
typedef struct {
    ASLR_LargeHeader Header;                   // 0: Tag = 0x8D
    uint8_t          RevisionId;               // 3: 1
    uint16_t         Flags;                    // 4
    uint8_t          PinPullConfiguration;     // 6
    uint16_t         FunctionNumber;           // 7: provider-specific
    uint16_t         PinTableOffset;           // 9
    uint8_t          ResourceSourceIndex;      // 11: reserved, zero
    uint16_t         ResourceSourceNameOffset; // 12
    uint16_t         VendorDataOffset;         // 14
    uint16_t         VendorDataLength;         // 16
} ASLR_PinFunction;

// ACPI table 6.61: PinConfig
typedef struct {
    ASLR_LargeHeader Header;                   // 0: Tag = 0x8F
    uint8_t          RevisionId;               // 3: 1
    uint16_t         Flags;                    // 4
    uint8_t          _TYP;                     // 6: configuration type
    uint32_t         _VAL;                     // 7: configuration value
    uint16_t         PinTableOffset;           // 11
    uint8_t          ResourceSourceIndex;      // 13: reserved, zero
    uint16_t         ResourceSourceNameOffset; // 14
    uint16_t         VendorDataOffset;         // 16
    uint16_t         VendorDataLength;         // 18
} ASLR_PinConfig;

// ACPI table 6.62: PinGroup
typedef struct {
    ASLR_LargeHeader Header;              // 0: Tag = 0x90
    uint8_t          RevisionId;          // 3: 1
    uint16_t         Flags;               // 4
    uint16_t         PinTableOffset;      // 6
    uint16_t         ResourceLabelOffset; // 8
    uint16_t         VendorDataOffset;    // 10
    uint16_t         VendorDataLength;    // 12
} ASLR_PinGroup;

// ACPI table 6.63: PinGroupFunction
typedef struct {
    ASLR_LargeHeader Header;                    // 0: Tag = 0x91
    uint8_t          RevisionId;                // 3: 1
    uint16_t         Flags;                     // 4
    uint16_t         _FUN;                      // 6: provider-specific function
    uint8_t          ResourceSourceIndex;       // 8: reserved, zero
    uint16_t         ResourceSourceNameOffset;  // 9
    uint16_t         ResourceSourceLabelOffset; // 11
    uint16_t         VendorDataOffset;          // 13
    uint16_t         VendorDataLength;          // 15
} ASLR_PinGroupFunction;

// ACPI table 6.64: PinGroupConfig
typedef struct {
    ASLR_LargeHeader Header;                    // 0: Tag = 0x92
    uint8_t          RevisionId;                // 3: 1
    uint16_t         Flags;                     // 4
    uint8_t          _TYP;                      // 6
    uint32_t         _VAL;                      // 7
    uint8_t          ResourceSourceIndex;       // 11: reserved, zero
    uint16_t         ResourceSourceNameOffset;  // 12
    uint16_t         ResourceSourceLabelOffset; // 14
    uint16_t         VendorDataOffset;          // 16
    uint16_t         VendorDataLength;          // 18
} ASLR_PinGroupConfig;

// ACPI table 6.52: Interrupt
typedef struct {
    ASLR_LargeHeader Header;            // 0: Tag = 0x89
    uint8_t          InterruptFlags;    // 3
    uint8_t          InterruptCount;    // 4
    // InterruptCount 32-bit _INT values; optional resource source follows
} ASLR_ExtendedInterrupt;

// ACPI table 6.37: End Tag
typedef struct {
    uint8_t Tag;      // 0: 0x79
    uint8_t Checksum; // 1: checksum or zero
} ASLR_EndTag;

#pragma pack(pop)
```

Fixed-prefix sizes in declaration order are 3, 23, 18, 20, 14, 17, 20, 5 and 2 bytes. The field `Header.Length` is the large-item payload length; it is not an ASL `_LEN` address-range field. Similarly, the Pin Function table does not assign an ASL `_FUN` name to its `FunctionNumber`; `_FUN` is defined for Pin Group Function.

#### Flags and ASL Fields

Flags are integer fields rather than C bit-fields because C bit-field allocation order is implementation-defined. Bit positions below apply to the decoded little-endian flag value. Unlisted bits are reserved and must be zero.

| Descriptor and field                                         | Bits | ASL field | Meaning                                                      |
| ------------------------------------------------------------ | ---: | --------- | ------------------------------------------------------------ |
| GPIO `GeneralFlags`                                          |    0 | —         | `0` producer/consumer; `1` consumer                          |
| GPIO interrupt `InterruptAndIoFlags`                         |    0 | `_MOD`    | `0` level, `1` edge                                          |
|                                                              |  2:1 | `_POL`    | `0` active high, `1` active low, `2` active both; `3` reserved |
|                                                              |    3 | `_SHR`    | `0` exclusive, `1` shared                                    |
|                                                              |    4 | `_WKC`    | `0` not wake-capable, `1` wake-capable                       |
| GPIO I/O `InterruptAndIoFlags`                               |  1:0 | `_IOR`    | `0` input or output; `1` input only; `2` output only; `3` input or output with configuration preserved until explicitly changed |
|                                                              |    3 | `_SHR`    | `0` exclusive, `1` shared                                    |
| Pin Function `Flags`                                         |    0 | `_SHR`    | `0` exclusive, `1` shared                                    |
| Pin Configuration / Group Function / Group Configuration `Flags` |    0 | `_SHR`    | `0` exclusive, `1` shared                                    |
|                                                              |    1 | —         | `0` producer/consumer, `1` consumer                          |
| Pin Group `Flags`                                            |    0 | —         | `0` producer/consumer, `1` consumer                          |
| Extended Interrupt `InterruptFlags`                          |    0 | —         | `0` producer, `1` consumer                                   |
|                                                              |    1 | `_HE`     | `0` level, `1` edge                                          |
|                                                              |    2 | `_LL`     | `0` active high, `1` active low                              |
|                                                              |    3 | `_SHR`    | `0` exclusive, `1` shared                                    |
|                                                              |    4 | `_WKC`    | `0` not wake-capable, `1` wake-capable                       |

For GPIO interrupt connections, active-both requires edge trigger. For I/O restrictions `1` and `2`, ACPI requires preservation of the pin configuration while not in use. These restrictions describe permitted use and do not necessarily specify the exact hardware input/output enable bits.

For GPIO `_PPI`, `0` is default/no configuration applied, `1` pull-up, `2` pull-down, and `3` no pull. Values `4`-`0x7F` are reserved; `0x80`-`0xFF` are vendor-defined. `PinPullConfiguration` in Pin Function has the corresponding ACPI pull choices. `_DRS` uses hundredths of a milliampere; `_DBT` uses hundredths of a millisecond.

#### Pin Configuration Types

For `PinConfig` and `PinGroupConfig`, `_TYP` and `_VAL` use the following ACPI-defined values; see [Pin Configuration Types and Values](https://uefi.org/specs/ACPI/6.5_A/19_ASL_Reference.html#pin-configuration-types-and-values) and [Pin Group Configuration Types and Values](https://uefi.org/specs/ACPI/6.5_A/19_ASL_Reference.html#pin-group-configuration-types-and-values).

|        `_TYP` | Setting                           | `_VAL`                    |
| ------------: | --------------------------------- | ------------------------- |
|        `0x00` | Default: no configuration applied | Not applicable            |
|        `0x01` | Bias pull-up                      | Resistance in ohms        |
|        `0x02` | Bias pull-down                    | Resistance in ohms        |
|        `0x03` | Bias default                      | Not applicable            |
|        `0x04` | Bias disable                      | Not applicable            |
|        `0x05` | Bias high impedance               | Not applicable            |
|        `0x06` | Bias bus hold                     | Not applicable            |
|        `0x07` | Drive open drain                  | Not applicable            |
|        `0x08` | Drive open source                 | Not applicable            |
|        `0x09` | Drive push-pull                   | Not applicable            |
|        `0x0A` | Drive strength                    | Milliamperes              |
|        `0x0B` | Slew rate                         | Hardware-specific format  |
|        `0x0C` | Input debounce                    | Microseconds              |
|        `0x0D` | Input Schmitt trigger             | `0` disabled, `1` enabled |
| `0x0E`-`0x7F` | Reserved                          | Reserved                  |
| `0x80`-`0xFF` | Vendor-defined                    | Vendor-defined            |

When a separate pin configuration descriptor sets bias, debounce or drive strength, use the corresponding default pull, zero debounce or zero drive-strength field in the overlapping GPIO/Pin Function descriptor, as specified by ACPI, to avoid conflicting requests. Providers must support the requested values.

#### Variable-Length Fields

- GPIO Connection, Pin Function, Pin Configuration and Pin Group carry a pin table of consecutive little-endian 16-bit provider-relative `_PIN` values. In GPIO Connection, `0xFFFF` means no pin and must not identify a configured pad.
- GPIO Connection, Pin Function and Pin Configuration use `PinTableOffset` and `ResourceSourceNameOffset`; Pin Group uses `PinTableOffset` and `ResourceLabelOffset`. For a pin table, its count is the validated byte distance between these offsets divided by two.
- The group function and group configuration descriptors reference a provider through Resource Source and a group through Resource Source Label. Names and labels are NUL-terminated strings. Optional vendor data is `_VEN`; `VendorDataOffset` remains valid even when `VendorDataLength` is zero.
- Extended Interrupt carries `InterruptCount` consecutive little-endian 32-bit `_INT` values. This profile requires one selected interrupt. If Resource Source is present, its index byte and NUL-terminated name follow the interrupt table; otherwise both are absent. Follow ACPI's rules for the reserved index.
- This profile defines no vendor-data format. Reject vendor data and vendor-defined pull or configuration values rather than silently ignoring them.

All offsets are relative to the first byte of their descriptor. Validate ordering, lengths, arithmetic and termination against the descriptor's total length before accessing variable data.

#### Controller, Group and Interrupt Associations

A GPIO Connection record is owned by the consuming device; its Resource Source identifies the GPIO controller. A Pin Function or Pin Configuration descriptor names its provider in Resource Source.

A Pin Group descriptor is owned by the controller identified by the record's `OwnerPath`. A group reference identifies this controller by Resource Source and matches Resource Source Label to the Pin Group's non-empty Resource Label. The input must include the provider's corresponding Pin Group descriptor, including during reconfiguration. A group definition identifies pins and does not by itself request a pin change. A group operation applies to every pin in that group.

An Extended Interrupt descriptor describes an interrupt resource, not a GPIO-to-interrupt routing operation. It does not choose an APIC, SCI, SMI or NMI route or associate a GPIO pin with an interrupt number. Such a relationship must come from a separately documented platform mechanism, not descriptor ordering.

#### Original GPIO Settings

| Original setting                                             | Standard descriptor mapping                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| Socket, die, group, pin                                      | Provider path and `_PIN`, via a documented platform mapping. An original GPIO group is not automatically an ACPI Pin Group. |
| Pad mode                                                     | Pin Function or Pin Group Function, using provider-specific function numbers; original native-mode numbers are not automatically equivalent. |
| Direction                                                    | GPIO I/O restriction indicates permitted usage, not every hardware direction. Inverted input and both-disabled have no direct I/O restriction equivalent. |
| Termination                                                  | Pull choice via GPIO/Pin Function; exact resistance via Pin Configuration `_TYP = 0x01` or `0x02`, if supported. Native-function-controlled termination requires provider-specific behavior. |
| Output type                                                  | Pin Configuration `_TYP = 0x07` for open drain or `0x09` for push-pull, if supported. |
| Drive strength                                               | GPIO `_DRS` or Pin Configuration `_TYP = 0x0A`, in their respective units; mapping a silicon-defined level requires provider documentation. |
| Trigger, polarity, wake                                      | GPIO interrupt flags describe trigger, polarity and wake capability, subject to ACPI and controller support. `_WKC` describes capability, not necessarily a request to enable or disable hardware wake. |
| Output state, host ownership, reset domain, locks, interrupt route | No direct equivalent is defined by the selected descriptors. |

An absent configuration operation requests no change to that property. Descriptor defaults have their ACPI meanings, not the original `_MAX` encodings. If a non-default original setting cannot be expressed using these descriptors and documented platform mappings, the host must use another explicitly specified platform interface or report it unsupported; it must not silently drop it.

#### Example Descriptor Block

This block describes a GPIO interrupt on `\_SB.GPO0`, pin 5: edge-triggered, active-low, exclusive, wake-capable and pulled up. The enclosing record supplies the consuming device's owner path.

```text
8C 20 00             GPIO Connection; payload length 32
01 00                Revision 1; interrupt connection
01 00 13 00          Consumer; edge, active-low, exclusive, wake-capable
01 00 00 00 00       Pull-up; drive strength 0; debounce 0
17 00 00             Pin table offset 23; Resource Source Index 0
19 00 23 00 00 00    Source offset 25; vendor offset 35; vendor length 0
05 00                _PIN = 5
5C 5F 53 42 2E 47 50 4F 30 00   "\_SB.GPO0", NUL-terminated
79 00                End Tag; checksum not supplied
```

The example does not select a system interrupt number or route. Its settings and provider-relative pin must be supported by the platform.

#### SMBIOS

| SMBIOS Type | Structure |
|-------------|-----------|
| Type 16 | Physical Memory Array |
| Type 17 | Memory Device |
| Type 19 | Memory Array Mapped Address |

#### ACPI

| ACPI Table | Present when |
|------------|--------------|
| [SRAT](https://uefi.org/specs/ACPI/6.5_A/05_ACPI_Software_Programming_Model.html#system-resource-affinity-table-srat) | the SoC supports NUMA |
| [SLIT](https://uefi.org/specs/ACPI/6.5_A/05_ACPI_Software_Programming_Model.html#system-locality-information-table-slit) | the SoC supports NUMA |
| [PMTT](https://uefi.org/specs/ACPI/6.5_A/05_ACPI_Software_Programming_Model.html#platform-memory-topology-table-pmtt) | the platform has persistent memory (NVDIMM) or a multi-controller / multi-level memory topology |
| [PPTT](https://uefi.org/specs/ACPI/6.5_A/05_ACPI_Software_Programming_Model.html#processor-properties-topology-table-pptt) | for multi cluster systems with multiple CPU nodes (if applicable) |
| [HMAT](https://uefi.org/specs/ACPI/6.5_A/05_ACPI_Software_Programming_Model.html#heterogeneous-memory-attribute-table-hmat) | heterogeneous or tiered memory is present |
| CEDT | the SoC supports CXL |

## SFI_STAGE_SI_RECONFIG

### Input

#### Root Bridge Resource Map

Root Bridge Resource Map is a collection of UPCI record (one per root bridge) defining proposed resource configuration for each root bridge described by the `SFIRootBridgeConfiguration`.

```c
typedef struct {
    UPCIRecord Record;
    uint16_t RootBridgeId;    // Root bridge ID
    // ACPI Resource Descriptors Block
} SFIRootBridgeResourceMap;
```

#### ACPI Resource Descriptors Block 

ACPI Resource Descriptors Block is a set of standard Dword, QWord and Extended Address Space Descriptors defined in [ACPI Spec v6.5  section 6.4](https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#resource-data-types-for-acpi) , terminated by the ["End Tag"]( https://uefi.org/specs/ACPI/6.5_A/06_Device_Configuration.html#end-tag).

### Output

The output depends on the status returned by the `InitializeSilicon`

#### Success / Reset Required

None

#### Error (Configuration Cannot be Applied)

`SFIRootBridgeResourceMap` updated with the proposed resources.

***Note:*** Silicon FW returns root bridge configuration without applying it. Host FW must explicitly call `SFI_STAGE_SI_RECONFIG` to apply the proposed configuration.

## SFI_STAGE_RESET_REQUEST

### Input

None

### Output

None

## SFI_STAGE_FINAL_SYS_RSC_MAP

### Input

None

### Output

None

## SFI_STAGE_PREPARE_FOR_OS_HANDOFF

### Input

None

### Output

None

## SFI_STAGE_EXIT_HOST_FW

### Input

None

### Output

None 

