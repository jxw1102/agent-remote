#ifndef WORKSHOP_SSL_HPP
#define WORKSHOP_SSL_HPP
#include "workshopipsan.hpp"
#include <QNetworkReply>
#include <QSslConfiguration>
#include <QSslError>
#include <QUrl>
// Qt4's hostname checker omits IP SANs. Correct only that specific result,
// after Qt has verified the public CA chain and time validity without error.
static void workshopCorrectIPMismatch(QNetworkReply *reply, const QList<QSslError> &errors, const QString &configuredOrigin) {
#if defined(VARIANT_WORKSHOP)
    const QString approved = QLatin1String("https://69.10.41.70:8443");
    if (!reply || configuredOrigin != approved || errors.isEmpty()) return;
    const QUrl url=reply->url();
    if(url.scheme()!=QLatin1String("https") || url.host()!=QLatin1String("69.10.41.70") ||
       url.port()!=8443 || !url.userInfo().isEmpty()) return;
    const QSslCertificate leaf=reply->sslConfiguration().peerCertificate();
    if(leaf.isNull()) return;
    for(int i=0;i<errors.size();++i)
        if(errors.at(i).error()!=QSslError::HostNameMismatch || errors.at(i).certificate()!=leaf) return;
    const QByteArray der=leaf.toDer();
    if(!workshopExactIPSan(reinterpret_cast<const unsigned char *>(der.constData()),der.size())) return;
    reply->ignoreSslErrors(errors); // Exact certified mismatch only; never ignore other errors.
#else
    Q_UNUSED(reply); Q_UNUSED(errors); Q_UNUSED(configuredOrigin);
#endif
}
#endif
