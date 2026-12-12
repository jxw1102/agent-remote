#ifndef WORKSHOP_CA_HPP
#define WORKSHOP_CA_HPP
#include <QFile>
#include <openssl/sha.h>
#include <QSslCertificate>
#include <QSslSocket>
// Official self-signed ISRG Root X1, DER SHA256 pinned. Supplement the old
// platform store; do not replace it or trust the server leaf/intermediates.
static void workshopInstallPublicRoot() {
#if defined(VARIANT_WORKSHOP)
    static bool added=false;
    if(added)return;
    QFile file(QLatin1String(":/workshop-isrg-root-x1.pem"));
    if(!file.open(QIODevice::ReadOnly))return;
    const QByteArray bytes=file.read(8193);
    if(bytes.size()>8192)return;
    const QList<QSslCertificate> roots=QSslCertificate::fromData(bytes,QSsl::Pem);
    if(roots.size()!=1)return;
    const QByteArray der=roots.first().toDer();
    unsigned char raw[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char *>(der.constData()),der.size(),raw);
    const QByteArray digest=QByteArray(reinterpret_cast<const char *>(raw),sizeof(raw)).toHex();
    if(digest!="96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6")return;
    QSslSocket::addDefaultCaCertificates(roots);
    added=true;
#endif
}
#endif
