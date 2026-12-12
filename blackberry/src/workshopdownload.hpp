#ifndef WORKSHOPDOWNLOAD_HPP
#define WORKSHOPDOWNLOAD_HPP
#include <openssl/sha.h>
#include <stdint.h>
#include <stddef.h>
// Shared streaming verifier: no complete BAR is held in memory.
class WorkshopDownloadVerifier {
public:
    static const uint64_t Limit = 256ULL * 1024 * 1024;
    WorkshopDownloadVerifier():m_expected(0),m_received(0),m_valid(false) {}
    bool begin(uint64_t expected) {
        m_expected=expected;m_received=0;m_valid=expected>0 && expected<=Limit;
        if(m_valid) SHA256_Init(&m_hash);
        return m_valid;
    }
    bool append(const char *data,size_t size) {
        if(!m_valid || size>m_expected-m_received) {m_valid=false;return false;}
        SHA256_Update(&m_hash,data,size);m_received+=size;return true;
    }
    bool finish(unsigned char digest[SHA256_DIGEST_LENGTH]) {
        if(!m_valid || m_received!=m_expected) return false;
        SHA256_Final(digest,&m_hash);m_valid=false;return true;
    }
private:
    uint64_t m_expected,m_received;
    bool m_valid;
    SHA256_CTX m_hash;
};
#endif
