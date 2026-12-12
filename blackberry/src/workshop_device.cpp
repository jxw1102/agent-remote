#include "apiclient.hpp"
#include "workshop.hpp"

QObject *ApiClient::workshop() const { return m_workshop; }
void ApiClient::connectDevice() { if (workshopApp()) m_workshop->connectDevice(); }
void ApiClient::disconnectDevice() { if (workshopApp()) m_workshop->disconnectDevice(); }
void ApiClient::downloadAndInstall() { if (workshopApp()) m_workshop->installSelected(); }
void ApiClient::testOnDevice() { if (workshopApp()) m_workshop->installSelected(); }

#include <QUrl>
#include "brand.hpp"
bool ApiClient::setWorkshopServer(const QString &url) {
    // The Workshop service is fixed at build time. Generic profiles use saveProfile.
    Q_UNUSED(url);
    return false;
}

void ApiClient::onWorkshopAttachment(const QString &path) {
    m_lastAttachmentPath=path;
    ++m_attachRev;
    emit attachChanged();
    setTranscriptStatus(QString());
}
