// Fast BIP-39 checksum scan over a range of phrase indices. See bip39.py for the caller.
// usage: scan shuffle start count key0..key5(hex) n_words word:bipidx:count ...
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned __int128 u128;
static const uint32_t K[64] = {
0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define ROR(x,n) (((x)>>(n))|((x)<<(32-(n))))

static uint8_t sha_first_byte(const uint8_t *msg16) {
    uint32_t w[64], a, b, c, d, e, f, g, h, t1, t2;
    for (int i = 0; i < 4; i++) w[i] = ((uint32_t)msg16[4*i]<<24)|((uint32_t)msg16[4*i+1]<<16)|((uint32_t)msg16[4*i+2]<<8)|msg16[4*i+3];
    w[4] = 0x80000000u;
    for (int i = 5; i < 15; i++) w[i] = 0;
    w[15] = 128;
    for (int i = 16; i < 64; i++) {
        uint32_t s0 = ROR(w[i-15],7)^ROR(w[i-15],18)^(w[i-15]>>3);
        uint32_t s1 = ROR(w[i-2],17)^ROR(w[i-2],19)^(w[i-2]>>10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    a=0x6a09e667;b=0xbb67ae85;c=0x3c6ef372;d=0xa54ff53a;e=0x510e527f;f=0x9b05688c;g=0x1f83d9ab;h=0x5be0cd19;
    for (int i = 0; i < 64; i++) {
        t1 = h + (ROR(e,6)^ROR(e,11)^ROR(e,25)) + ((e&f)^(~e&g)) + K[i] + w[i];
        t2 = (ROR(a,2)^ROR(a,13)^ROR(a,22)) + ((a&b)^(a&c)^(b&c));
        h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
    }
    return (uint8_t)((0x6a09e667u + a) >> 24);
}

static int checksum_ok(const int *ids, const int *bip) {
    u128 n = 0;
    for (int i = 0; i < 11; i++) n = (n << 11) | (uint32_t)bip[ids[i]];
    uint32_t last = (uint32_t)bip[ids[11]];
    u128 ent = (n << 7) | (last >> 4);
    n = last;
    uint8_t m[16];
    for (int i = 15; i >= 0; i--) { m[i] = (uint8_t)(ent & 0xff); ent >>= 8; }
    return (sha_first_byte(m) >> 4) == (uint8_t)(n & 0xF);
}

static uint64_t mixf(uint64_t x, uint64_t key) {
    x = (x ^ key) * 0x9E3779B97F4A7C15ULL;
    x ^= x >> 29;
    x *= 0xBF58476D1CE4E5B9ULL;
    x ^= x >> 32;
    return x;
}

static int nd;
static int counts0[12];

static void unrank(uint64_t k, uint64_t total, int *out) {
    int counts[12];
    memcpy(counts, counts0, sizeof(int) * nd);
    uint64_t ways = total;
    for (int pos = 0; pos < 12; pos++) {
        int left = 12 - pos;
        for (int i = 0; i < nd; i++) {
            if (counts[i] == 0) continue;
            uint64_t w = ways * counts[i] / left;
            if (k < w) { out[pos] = i; counts[i]--; ways = w; break; }
            k -= w;
        }
    }
}

static int next_perm(int *a) {
    int i = 10;
    while (i >= 0 && a[i] >= a[i+1]) i--;
    if (i < 0) return 0;
    int j = 11;
    while (a[j] <= a[i]) j--;
    int t = a[i]; a[i] = a[j]; a[j] = t;
    for (int l = i + 1, r = 11; l < r; l++, r--) { t = a[l]; a[l] = a[r]; a[r] = t; }
    return 1;
}

int main(int argc, char **argv) {
    if (argc < 11) return 2;
    int shuffle = atoi(argv[1]);
    uint64_t start = strtoull(argv[2], 0, 10), count = strtoull(argv[3], 0, 10);
    uint64_t keys[6];
    for (int i = 0; i < 6; i++) keys[i] = strtoull(argv[4 + i], 0, 16);
    nd = atoi(argv[10]);
    char *names[12]; int bip[12];
    for (int i = 0; i < nd; i++) {
        char *s = strdup(argv[11 + i]);
        char *c2 = strrchr(s, ':'); *c2 = 0; counts0[i] = atoi(c2 + 1);
        char *c1 = strrchr(s, ':'); *c1 = 0; bip[i] = atoi(c1 + 1);
        names[i] = s;
    }
    uint64_t total = 1;
    { uint64_t f = 1; for (int i = 2; i <= 12; i++) f *= i; total = f; for (int i = 0; i < nd; i++) { uint64_t g = 1; for (int j = 2; j <= counts0[i]; j++) g *= j; total /= g; } }
    if (start >= total) return 0;
    if (start + count > total) count = total - start;
    int bits = 2;
    { uint64_t t = total - 1; int b = 0; while (t) { b++; t >>= 1; } if (b > bits) bits = b; }
    bits += bits % 2;
    int half = bits / 2;
    uint64_t mask = (1ULL << half) - 1;
    static char buf[1 << 16];
    setvbuf(stdout, buf, _IOFBF, sizeof buf);
    int perm[12];
    if (!shuffle) unrank(start, total, perm);
    for (uint64_t j = 0; j < count; j++) {
        if (shuffle) {
            uint64_t i = start + j;
            if (total > 1) {
                for (;;) {
                    uint64_t l = i >> half, r = i & mask;
                    for (int q = 0; q < 6; q++) { uint64_t nl = r; r = l ^ (mixf(r, keys[q]) & mask); l = nl; }
                    i = (l << half) | r;
                    if (i < total) break;
                }
            }
            unrank(i, total, perm);
        }
        if (checksum_ok(perm, bip)) {
            for (int p = 0; p < 12; p++) { fputs(names[perm[p]], stdout); fputc(p == 11 ? '\n' : ' ', stdout); }
        }
        if (!shuffle && !next_perm(perm)) break;
    }
    return 0;
}
