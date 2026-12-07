"""The four Defense-in-Depth layers of MediPortal.

    app_layer   Application: input validation, output encoding, security
                headers, login throttling and TOTP multi-factor authentication
    os_layer    Operating system: shell-free process execution
    db_layer    Database: parameterised queries, read-only connections and
                integrity triggers
    data_layer  Data: field encryption with per-patient keys, Ed25519
                signatures and a keyed (HMAC) hash-chained audit log
"""
