#!/usr/bin/env python3
"""Fail-closed, pinned-source experimental QUIC AES-GCM offload."""
from pathlib import Path
import sys

core, quic = map(Path, sys.argv[1:3])
sdk = core / "third_party/go-zx279133-sec"

def edit(path, replacements):
    text = path.read_text()
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f"{path}: expected exactly one match: {old!r}")
        text = text.replace(old, new, 1)
    path.write_text(text)

# Only count successfully completed normal-sized QUIC operations, never TLS
# records or failed authentication. Large SDK paths retain general counters.
edit(sdk / "stats.go", [
    ('\tAESGCM AlgStats', '\tQUICAESGCM AlgStats \x60json:"quic_aes_gcm"\x60\n\tAESGCM AlgStats'),
    ('\taesGCM atomicAlgStats', '\tquicAESGCM atomicAlgStats\n\taesGCM atomicAlgStats'),
    ('\t\tAESGCM: sdkStats.aesGCM.snapshot(),', '\t\tQUICAESGCM: sdkStats.quicAESGCM.snapshot(),\n\t\tAESGCM: sdkStats.aesGCM.snapshot(),'),
    ('\tsdkStats.aesGCM.reset()', '\tsdkStats.quicAESGCM.reset()\n\tsdkStats.aesGCM.reset()'),
])
edit(sdk / "sec_linux.go", [
    ('type hwGCM struct {\n', 'type hwGCM struct {\n\tquic bool\n'),
    ('func NewAESGCM(key []byte) (cipher.AEAD, error) {', '''// NewQUICAESGCM uses the same audited SDK fallback path, with separate counters.
func NewQUICAESGCM(key []byte) (cipher.AEAD, error) {
    a, err := NewAESGCM(key)
    if hw, ok := a.(*hwGCM); ok {
        hw.quic = true
    }
    return a, err
}

func NewAESGCM(key []byte) (cipher.AEAD, error) {'''),
    ('\tsdkStats.aesGCM.tx.recordHW(pLen)\n\treturn ret', '\tsdkStats.aesGCM.tx.recordHW(pLen)\n\tif g.quic { sdkStats.quicAESGCM.tx.recordHW(pLen) }\n\treturn ret'),
    ('\tsdkStats.aesGCM.rx.recordHW(pLen)\n\treturn ret, nil', '\tsdkStats.aesGCM.rx.recordHW(pLen)\n\tif g.quic { sdkStats.quicAESGCM.rx.recordHW(pLen) }\n\treturn ret, nil'),
])
edit(sdk / "sec_other.go", [
    ('func NewAESGCM(key []byte) (cipher.AEAD, error) {', '''func NewQUICAESGCM(key []byte) (cipher.AEAD, error) { return NewAESGCM(key) }

func NewAESGCM(key []byte) (cipher.AEAD, error) {'''),
])

# Leave QUIC initial/header protection, ChaCha20, packet-number nonce XOR,
# TLS negotiation and FIPS-specific paths unchanged. Opt-in at runtime.
edit(quic / "internal/handshake/cipher_suite.go", [
    ('\t"crypto/cipher"\n', '\t"crypto/cipher"\n\t"os"\n\t"sync"\n\n\t"zte/zx279133sec"\n'),
    ('''\taes, err := aes.NewCipher(key)
\tif err != nil {
\t\tpanic(err)
\t}
\taead, err := cipher.NewGCM(aes)
\tif err != nil {
\t\tpanic(err)
\t}''', '''\tblock, err := aes.NewCipher(key)
\tif err != nil { panic(err) }
\tsoftware, err := cipher.NewGCM(block)
\tif err != nil { panic(err) }
\tvar aead cipher.AEAD = software
\tswitch os.Getenv("SINGBOX_QUIC_ZXSEC") {
\tcase "1":
\t\tif hw, hwErr := zx279133sec.NewQUICAESGCM(key); hwErr == nil && hw != nil {
\t\t\taead = hw
\t\t}
\tcase "tx":
\t\taead = &quicTXOnlyAEAD{sw: software, key: append([]byte(nil), key...)}
\t}'''),
])

# TX-only wrapper never calls the hardware constructor from Open. Read-key
# objects consequently never consume SEC sessions. Use the standard AEAD for
# authentication on RX; preserve exact in-place and nonce semantics.
with (quic / "internal/handshake/cipher_suite.go").open("a") as f:
    f.write('''

// quicTXOnlyAEAD lazily allocates SEC exclusively on first Seal.
type quicTXOnlyAEAD struct {
    sw cipher.AEAD
    key []byte
    once sync.Once
    tx cipher.AEAD
}

func (a *quicTXOnlyAEAD) NonceSize() int { return a.sw.NonceSize() }
func (a *quicTXOnlyAEAD) Overhead() int { return a.sw.Overhead() }
func (a *quicTXOnlyAEAD) Seal(dst, nonce, plaintext, aad []byte) []byte {
    a.once.Do(func() {
        defer func() { clear(a.key); a.key = nil }()
        a.tx = a.sw
        if hw, err := zx279133sec.NewQUICAESGCM(a.key); err == nil && hw != nil {
            a.tx = hw
        }
    })
    return a.tx.Seal(dst, nonce, plaintext, aad)
}
func (a *quicTXOnlyAEAD) Open(dst, nonce, ciphertext, aad []byte) ([]byte, error) {
    return a.sw.Open(dst, nonce, ciphertext, aad)
}
// Close is called only once the caller has ceased using the AEAD.
func (a *quicTXOnlyAEAD) Close() error {
    a.once.Do(func() { clear(a.key); a.key = nil; a.tx = a.sw })
    zx279133sec.CloseAEAD(a.tx)
    return nil
}
''')

print("Patched QUIC AES-GCM with opt-in TX-only mode and separate counters.")
