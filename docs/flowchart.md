# Program flowchart

```mermaid
flowchart TD
    A([Start]) --> B[Login / First-time setup screen]
    B -- Unlock existing vault --> C[/Enter master password/] --> D[Derive PBKDF2 key and decrypt vault.json]
    B -- First time? Create vault --> E[/Enter and confirm master password/]
    E --> P{Meets strength requirements & matches?}
    P -- No --> Q[Show inline feedback and ask again] --> E
    P -- Yes --> R[Save new encrypted vault & log vault_created] --> H
    D --> G{Decryption OK?}
    G -- No --> I[Log login_failed & show error] --> C
    G -- Yes --> L1[Log login_success] --> H{Dashboard / Menu}
    H -- Add / Edit --> J[/Enter or generate credentials/]
    J --> S{Meets strength requirements?}
    S -- No --> T[Show weak password reminder<br/>saving is optional]
    S -- Yes --> U[Show strong password status]
    T --> V[Update vault] --> K[Encrypt & atomic save]
    U --> V
    H -- View / Copy --> L[Show entry & auto-clear clipboard in 20s] --> H
    H -- Delete --> M[Confirm & remove entry] --> K
    H -- Search / List --> N[Filter or show sites] --> H
    H -- Audit Log --> AL[View audit.log events] --> H
    K --> H
    H -- Lock / Idle Timeout / Quit --> LO[Wipe memory, close dialogs, log event] --> Z([Locked / Exit])
```
