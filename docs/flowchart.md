# Program flowchart

The CLI and GUI share the same encrypted `vault.json` format and `Vault` implementation. GUI-specific clipboard cleanup and failed-save rollback are shown in the lower flow.

```mermaid
flowchart TD
    A([Start]) --> B{Launch interface}
    B -- CLI --> C[Prompt for master password]
    B -- GUI --> D[Show login screen]
    D --> E[/Enter master password/]
    E --> F{Vault file exists?}
    C --> F

    F -- No --> G{New master password meets strength rules?}
    G -- No --> H[Show strength requirements]
    H --> C
    H --> E
    G -- Yes --> I[Generate random salt and derive key]
    I --> J[Create empty vault]
    J --> K[Encrypt and atomically save vault]
    K --> L[Restrict file permissions where supported]
    L --> M[Open vault session]

    F -- Yes --> N[Read vault JSON]
    N --> O{File format and salt valid?}
    O -- No --> P[Report malformed or unreadable vault]
    P --> Z([Exit / retry login])
    O -- Yes --> Q[Derive key from entered master password and stored salt]
    Q --> R[Authenticate and decrypt Fernet payload]
    R --> S{Decryption and credential validation succeed?}
    S -- No --> T[Report wrong password, corruption, or invalid entries]
    T --> Z
    S -- Yes --> M

    M --> U{Choose operation}
    U -- Add/update --> V[/Enter site, username, password/]
    V --> W{Password left blank?}
    W -- Yes --> X[Generate password with secrets]
    W -- No --> Y[Use entered password]
    X --> AA[Check strength and show guidance]
    Y --> AA
    AA --> AB{Site already exists?}
    AB -- Yes --> AC[Ask for update confirmation]
    AB -- No --> AD[Update in-memory entries]
    AC -- Decline --> U
    AC -- Confirm --> AD
    AD --> AE[Encrypt vault and write same-directory temporary file]
    AE --> AF[Flush and fsync temporary file]
    AF --> AG[Atomically replace vault file]
    AG --> AH{Save succeeded?}
    AH -- No, GUI --> AI[Restore prior in-memory entry and show error]
    AH -- No, CLI --> AJ[Show save error; prior on-disk file remains intact]
    AI --> U
    AJ --> U
    AH -- Yes --> U

    U -- Get/view --> AK[Find entry and display credentials]
    AK --> U
    U -- List --> AL[Show sorted site names]
    AL --> U
    U -- Delete --> AM[Confirm deletion and remove entry in memory]
    AM --> AE
    U -- Generate --> AN[Generate secure password]
    AN --> AO{Copy from GUI?}
    AO -- Yes --> AP[Copy to clipboard and schedule cleanup]
    AP --> AQ[After 30 seconds, clear only if clipboard still matches]
    AQ --> U
    AO -- No --> U
    U -- Logout / quit --> AR[GUI: clear copied value if still present; discard vault session]
    AR --> Z
```

## Security and persistence notes

- Vault data remains encrypted with Fernet using a PBKDF2-HMAC-SHA256-derived key and a random 16-byte salt.
- Saving writes encrypted data to a temporary file in the vault directory, flushes and synchronizes it, then uses `os.replace` so a failed replacement does not truncate the existing vault. Temporary files are cleaned up when possible.
- The temporary file is assigned mode `0600` on POSIX-style systems where supported. This does not defend against malware or users with equivalent privileges.
- On GUI clipboard copy, McSecurity schedules cleanup after 30 seconds and clears the value on logout/close only if the clipboard still contains the secret. Other clipboard software may retain its own copy.
- New master passwords must meet the strength rules. Existing vaults continue to use their original master password, and weak stored passwords remain allowed after a reminder.
- Losing the master password or vault file still means the data cannot be recovered; there is no recovery or cloud backup feature.
```