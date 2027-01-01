# Experimental QUIC ZXSEC candidate — do not install as firmware

The candidate is isolated from the production build and release workflow. It does not overwrite Momo, enable NPU direct-TUN, modify routing, or replace the official updater. The core is pinned to a ZXSEC fork release and QUIC dependency revision. QUIC AES-GCM offload is opt-in: SINGBOX_QUIC_ZXSEC=tx uses hardware TX and software RX; 1 retains full hardware mode; 0 (default) is software QUIC. The TX-only wrapper creates the hardware session lazily on Seal, never on Open; ChaCha20 and software fallback remain intact. Normal-sized successful hardware QUIC operations are counted separately at /zxsec -> dataplane.quic_aes_gcm. These are QUIC counters, not specifically HY2 counters: test an isolated HY2 connection.

## Test with an actual F7005MV3 (SSH)

Download the candidate Actions artifact, extract locally, and transfer its four files to a directory under /tmp on the router. Do not overwrite /usr/bin/sing-box. Verify the SHA256SUMS manifest, then:

```sh
chmod +x sing-box quic-zxsec-selftest
sha256sum -c SHA256SUMS
./sing-box version
./sing-box -D /etc/momo/run check
QUIC_ZXSEC_REQUIRE_HW=1 ./quic-zxsec-selftest -test.run '^TestZXSECQUIC' -test.v
```

The physical test must report successful TX and RX operations in full mode, and successful TX with zero hardware RX in TX-only mode, and verify interoperability/authentication, not simply find the device file. A failure is a stop condition. Then use a separate mixed inbound bound to localhost on an unused port, a single HY2 outbound copied locally from the current config, and a loopback-only Clash API with password on an unused port; never send node credentials to CI. Run the candidate with SINGBOX_QUIC_ZXSEC=tx. Compare /zxsec dataplane.quic_aes_gcm counters before and after real HY2 upload/download. TX must increase while hardware RX must remain zero; unrelated TLS and QUIC flows must be excluded. Run an equal-load comparison with the flag disabled and measure CPU, throughput, stability. Test the full Momo profile and DNS/IPv6/PS5 rules in a controlled window before promotion. Do not switch the production firmware or updater until these gates are met.

## Known limits

The candidate uses the upstream fork's software fallback and hardware session finalizers; deterministic release at QUIC connection retirement, slot exhaustion stress, and physical device compatibility still need review and tests before production. Hardware count does not imply improved performance. Shared PD0 may be slower than software. AES-GCM must actually be negotiated; ChaCha20 remains software. The fork's slim build excludes some optional protocols; no claim of complete Momo config compatibility until live check. Firmware and updater are deliberately unchanged. Future release channel must verify hashes, allow rollback, and prevent official binaries from overwriting the experimental build.
