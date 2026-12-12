#ifndef WORKSHOP_IP_SAN_HPP
#define WORKSHOP_IP_SAN_HPP
#include <openssl/x509v3.h>
#include <cstring>
// Parse the actual X509 SAN extension, never scan DER for an OID or address.
// Only the approved fixed IPv4 address is accepted; duplicate SANs fail closed.
static bool workshopExactIPSan(const unsigned char *der, long size) {
    if (!der || size <= 0 || size > 65536) return false;
    const unsigned char *end = der;
    X509 *cert = d2i_X509(0, &end, size);
    if (!cert || end != der + size) { if(cert) X509_free(cert); return false; }
    int critical = -1;
    GENERAL_NAMES *names = (GENERAL_NAMES *)X509_get_ext_d2i(cert, NID_subject_alt_name, &critical, 0);
    bool matched = false;
    const unsigned char expected[4] = {69,10,41,70};
    if (names && critical != -2 && sk_GENERAL_NAME_num(names) <= 256) {
        for (int i=0; i<sk_GENERAL_NAME_num(names); ++i) {
            GENERAL_NAME *name = sk_GENERAL_NAME_value(names,i);
            if (name && name->type == GEN_IPADD && name->d.iPAddress &&
                ASN1_STRING_length(name->d.iPAddress)==4 &&
                std::memcmp(ASN1_STRING_data(name->d.iPAddress), expected, 4)==0) matched=true;
        }
    }
    if(names) GENERAL_NAMES_free(names);
    X509_free(cert);
    return matched;
}
#endif
