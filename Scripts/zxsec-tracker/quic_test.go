package handshake

import (
    "bytes"
    "crypto/aes"
    "crypto/cipher"
    "encoding/binary"
    "io"
    "os"
    "testing"

    "zte/zx279133sec"
)

// Cross-check exact QUIC nonce, AAD, ciphertext, authentication and in-place
// operation against stdlib, both with and without the opt-in.
func TestZXSECQUICInterop(t *testing.T) {
    for _, flag := range []string{"0", "1", "tx"} {
        t.Run("enabled="+flag, func(t *testing.T) {
            t.Setenv("SINGBOX_QUIC_ZXSEC", flag)
            for _, keySize := range []int{16, 32} {
                key := bytes.Repeat([]byte{0x43}, keySize)
                iv := bytes.Repeat([]byte{0x27}, 12)
                got := aeadAESGCMTLS13(key, iv)
                if closer, ok := got.(*xorNonceAEAD).aead.(io.Closer); ok {
                    defer closer.Close()
                }
                block, err := aes.NewCipher(key)
                if err != nil { t.Fatal(err) }
                want, err := cipher.NewGCM(block)
                if err != nil { t.Fatal(err) }
                for i, size := range []int{0, 1, 255, 256, 511, 512, 1200, 1350, 1450} {
                    pn := make([]byte, 8)
                    binary.BigEndian.PutUint64(pn, uint64(1+i))
                    nonce := bytes.Clone(iv)
                    for j, b := range pn { nonce[4+j] ^= b }
                    aad := bytes.Repeat([]byte{byte(i+1)}, 23)
                    msg := bytes.Repeat([]byte{byte(i+2)}, size)
                    ref := want.Seal(nil, nonce, msg, aad)
                    // Use QUIC's exact-overlap pattern.
                    buf := make([]byte, len(msg), len(msg)+got.Overhead())
                    copy(buf, msg)
                    ct := got.Seal(buf[:0], pn, buf, aad)
                    if !bytes.Equal(ct, ref) { t.Fatalf("AES-%d size=%d ciphertext mismatch", keySize*8, size) }
                    tampered := bytes.Clone(ct)
                    tampered[len(tampered)-1] ^= 1
                    if _, err := got.Open(nil, pn, tampered, aad); err == nil {
                        t.Fatalf("AES-%d size=%d accepted invalid tag", keySize*8, size)
                    }
                    badAAD := bytes.Clone(aad)
                    badAAD[0] ^= 1
                    if _, err := got.Open(nil, pn, ct, badAAD); err == nil {
                        t.Fatalf("AES-%d size=%d accepted invalid AAD", keySize*8, size)
                    }
                    pt, err := got.Open(ct[:0], pn, ct, aad)
                    if err != nil || !bytes.Equal(pt, msg) {
                        t.Fatalf("AES-%d size=%d decrypt mismatch: %v", keySize*8, size, err)
                    }
                }
            }
        })
    }
}

func TestZXSECQUICRequireHardware(t *testing.T) {
    if os.Getenv("QUIC_ZXSEC_REQUIRE_HW") != "1" {
        t.Skip("physical ZX279133 hardware test; set QUIC_ZXSEC_REQUIRE_HW=1")
    }
    t.Setenv("SINGBOX_QUIC_ZXSEC", "1")
    before := zx279133sec.SnapshotTelemetry().QUICAESGCM
    a := aeadAESGCMTLS13(bytes.Repeat([]byte{0x69},16), bytes.Repeat([]byte{0x19},12))
    if closer, ok := a.(*xorNonceAEAD).aead.(io.Closer); ok { defer closer.Close() }
    pn := make([]byte,8)
    payload := bytes.Repeat([]byte{0x3c},1200)
    aad := bytes.Repeat([]byte{0x07},23)
    for i := 1; i <= 16; i++ {
        binary.BigEndian.PutUint64(pn,uint64(i))
        ct := a.Seal(nil,pn,payload,aad)
        pt,err := a.Open(nil,pn,ct,aad)
        if err != nil || !bytes.Equal(pt,payload) { t.Fatalf("packet %d: %v",i,err) }
    }
    after := zx279133sec.SnapshotTelemetry().QUICAESGCM
    tx := after.TX.HWOps - before.TX.HWOps
    rx := after.RX.HWOps - before.RX.HWOps
    t.Logf("QUIC hardware successful tx=%d rx=%d",tx,rx)
    if tx == 0 || rx == 0 { t.Fatal("No physical SEC TX/RX use; software fallback is not a hardware pass") }
}


// Exercise Open before Seal and ensure the receiver never creates an SEC session.
func TestZXSECQUICTXOnlyDirection(t *testing.T) {
    t.Setenv("SINGBOX_QUIC_ZXSEC", "tx")
    key := bytes.Repeat([]byte{0x59}, 16)
    iv := bytes.Repeat([]byte{0x17}, 12)
    pn := make([]byte, 8)
    pn[7] = 1
    block, err := aes.NewCipher(key)
    if err != nil { t.Fatal(err) }
    sw, err := cipher.NewGCM(block)
    if err != nil { t.Fatal(err) }
    nonce := bytes.Clone(iv)
    nonce[11] ^= 1
    payload := bytes.Repeat([]byte{0x28}, 1200)
    aad := bytes.Repeat([]byte{0x33}, 23)
    ct := sw.Seal(nil, nonce, payload, aad)
    receiver := aeadAESGCMTLS13(key, iv)
    r, ok := receiver.(*xorNonceAEAD).aead.(*quicTXOnlyAEAD)
    if !ok { t.Fatal("TX-only mode not selected") }
    defer r.Close()
    before := zx279133sec.SnapshotTelemetry().QUICAESGCM
    pt, err := receiver.Open(nil, pn, ct, aad)
    if err != nil || !bytes.Equal(pt, payload) { t.Fatalf("software RX: %v", err) }
    if r.tx != nil { t.Fatal("RX unexpectedly initialized hardware TX session") }

    sender := aeadAESGCMTLS13(key, iv)
    s := sender.(*xorNonceAEAD).aead.(*quicTXOnlyAEAD)
    defer s.Close()
    if got := sender.Seal(nil, pn, payload, aad); !bytes.Equal(got, ct) { t.Fatal("TX ciphertext mismatch") }
    // Even a sender that has already used SEC must decrypt using software.
    pt, err = sender.Open(nil, pn, ct, aad)
    if err != nil || !bytes.Equal(pt, payload) { t.Fatalf("software RX after TX: %v", err) }
    after := zx279133sec.SnapshotTelemetry().QUICAESGCM
    tx := after.TX.HWOps - before.TX.HWOps
    rx := after.RX.HWOps - before.RX.HWOps
    t.Logf("TX-only hardware successful tx=%d rx=%d", tx, rx)
    if rx != 0 { t.Fatal("TX-only mode performed hardware RX") }
    if os.Getenv("QUIC_ZXSEC_REQUIRE_HW") == "1" && tx != 1 {
        t.Fatal("expected one successful hardware TX operation")
    }
}
