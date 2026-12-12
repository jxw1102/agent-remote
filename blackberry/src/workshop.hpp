#ifndef WORKSHOP_HPP
#define WORKSHOP_HPP
#include <QObject>
#include <QNetworkAccessManager>
#include <QNetworkReply>
#include <QSslError>
#include <QTcpServer>
#include <QTcpSocket>
#include <QProcess>
#include <QFile>
#include <QTimer>
#include <QVariantList>
#include "workshopdownload.hpp"
#include <QPointer>
class ApiClient;

// Workshop-only controller. Account credentials never enter the loopback gateway.
// The gateway accepts only authenticated build IDs and the checked local installer.
class Workshop : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList builds READ builds NOTIFY changed)
    Q_PROPERTY(QString selectedBuild READ selectedBuild WRITE setSelectedBuild NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(QString connectionStatus READ connectionStatus NOTIFY changed)
    Q_PROPERTY(bool connected READ connected NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(QString serverStatus READ serverStatus NOTIFY changed)
    Q_PROPERTY(bool serverStarting READ serverStarting NOTIFY changed)
    Q_PROPERTY(bool uploading READ uploading NOTIFY changed)
    Q_PROPERTY(bool canOpen READ canOpen NOTIFY changed)
public:
    Workshop(ApiClient *api, QNetworkAccessManager *accountNetwork, QObject *parent=0);
    QVariantList builds() const { return m_builds; }
    QString selectedBuild() const { return m_selected; }
    void setSelectedBuild(const QString &id);
    QString status() const { return m_status; }
    QString connectionStatus() const { return m_connection; }
    bool connected() const { return m_connected; }
    bool busy() const { return m_busy; }
    QString serverStatus() const { return m_serverStatus; }
    bool serverStarting() const { return m_startPending || !m_startJob.isEmpty(); }
    bool uploading() const { return m_uploadFile.isOpen(); }
    bool canOpen() const { return !m_package.isEmpty() && !m_busy; }
    Q_INVOKABLE void refresh();
    Q_INVOKABLE void startServer();
    Q_INVOKABLE void connectDevice();
    Q_INVOKABLE void disconnectDevice();
    Q_INVOKABLE void installSelected();
    Q_INVOKABLE void openInstalled();
    Q_INVOKABLE void uploadAttachment(const QString &path);
public slots:
    void reset();
signals:
    void changed();
    void attachmentReady(const QString &path);
private slots:
    void sslErrors(QNetworkReply *reply,const QList<QSslError> &errors);
    void finished(QNetworkReply *reply);
    void artifactData();
    void pollPairing();
    void pollServer();
    void sshFinished(int code, QProcess::ExitStatus status);
    void acceptConnection();
    void gatewayData();
    void gatewayDisconnected();
    void installFinished(int code, QProcess::ExitStatus status);
    void installTimeout();
    void launchFinished(int code, QProcess::ExitStatus status);
    void installerError(QProcess::ProcessError error);
    void sshError(QProcess::ProcessError error);
private:
    ApiClient *m_api;
    QNetworkAccessManager *m_account;
    QNetworkAccessManager m_network;
    QTcpServer m_gateway;
    QHash<QTcpSocket*,QByteArray> m_buffers;
    QPointer<QTcpSocket> m_installSocket;
    QProcess m_ssh, m_installer, m_launcher;
    QTimer m_pairPoll, m_installTimeout, m_serverPoll;
    QString m_startJob, m_startKey, m_serverStatus;
    bool m_startPending, m_serverPolling;
    QFile m_file, m_uploadFile;
    QString m_uploadName;
    QPointer<QNetworkReply> m_upload;
    WorkshopDownloadVerifier m_downloadVerifier;
    QPointer<QNetworkReply> m_download;
    QVariantList m_builds;
    QVariantMap m_build;
    QString m_selected, m_status, m_connection, m_pairing, m_token, m_keyPath;
    QString m_package, m_installedId, m_pendingBuild;
    qint64 m_expires;
    bool m_busy, m_connected, m_launchAfter;
    int m_redirects, m_pairGeneration;
    bool m_reconnectRequested;
    mutable bool m_installerAvailable;
    mutable qint64 m_probeAt;
    bool controlReady();
    QNetworkRequest request(const QString &path);
    QNetworkReply *send(const QString &path, const QString &kind, const QVariantMap &body=QVariantMap(), const QByteArray &method="GET");
    void startDownload(const QVariantMap &build);
    void followDownload(const QUrl &url);
    bool consumeArtifact(QNetworkReply *reply);
    void fail(const QString &message);
    void response(QTcpSocket *socket, int code, const QVariantMap &body);
    bool installerReady() const;
};
#endif
