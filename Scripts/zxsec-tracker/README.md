# Automatic upstream tracker for the F7005MV3 Momo ZXSEC channel

Scheduled at 02:45 UTC (10:45 UTC+8) daily, and manually via Actions. The tracker also runs on changes to its workflow and scripts on main.
It selects the latest stable release of trouvai11e/sing-box-zte, preserves its exact source commit, resolves its SagerNet/quic-go version, and applies the existing EXP2 exact-match patch. Any incompatible change fails the build instead of silently skipping a patch.
Existing EXP2 is the initial baseline. A push or manual run tests it without publishing a duplicate; scheduled runs skip unchanged releases. New versions get monotonically increasing hy2-zxsec-expN tags and the same archive format as the existing Momo updater. No update or overwrite of firmware releases or the experimental source branches.

Tests: SDK race tests, QUIC interoperability and tampered ciphertext/AAD rejection, TX-only direction and Momo-style schema checks, local-only HY2 loopback under software fallback, static ARM64 ELF and hash checks. CI does not have physical ZXSEC hardware and cannot certify performance or hardware compatibility. The default firmware selects TX hardware / RX software; only AES-GCM uses the engine, and the upstream SDK provides fallback. Releases remain prereleases; the dedicated updater checks SHA-256, validates the real Momo config and rolls back service startup failures.

Physical test: extract the archive to a temporary directory on a real F7005MV3, verify SHA256SUMS, then run:
```sh
chmod +x sing-box quic-zxsec-selftest
sha256sum -c SHA256SUMS
./sing-box version
QUIC_ZXSEC_REQUIRE_HW=1 ./quic-zxsec-selftest -test.run '^TestZXSECQUIC' -test.v
```
Use an isolated real HY2 connection in TX-only mode and inspect /zxsec telemetry, compare throughput and CPU to software mode. Expected hardware TX increases, hardware RX stays zero. Never upload node credentials to Actions. Do not infer faster performance from counters alone.

If a new upstream changes the SEC SDK, its QUIC dependency layout, release tag convention or test requirements, review the failed logs and update the patch/tests before releasing. No automatic destructive repair, downgrade or replacement of a published release is attempted.
