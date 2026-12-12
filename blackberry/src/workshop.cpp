#include "workshopssl.hpp"
#include "workshop.hpp"
#include "apiclient.hpp"
#include "brand.hpp"
#include <QSettings>
#include <bb/data/JsonDataAccess>
#include <QNetworkCookieJar>
#include <QNetworkProxy>
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QRegExp>
#include <QUrl>
#include <openssl/ec.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rand.h>
#include <openssl/sha.h>
#include <sys/statvfs.h>

static QByteArray json(const QVariantMap &body) { bb::data::JsonDataAccess j; QByteArray out; j.saveToBuffer(body,&out); return out; }
static QVariantMap object(const QByteArray &body) { bb::data::JsonDataAccess j; QVariant v=j.loadFromBuffer(body); return j.hasError()?QVariantMap():v.toMap(); }
static bool safeId(const QString &s) { return QRegExp("^[A-Za-z0-9_-]{1,128}$").exactMatch(s); }
static void sshString(QByteArray &out,const QByteArray &s) { quint32 n=s.size(); out.append(char(n>>24));out.append(char(n>>16));out.append(char(n>>8));out.append(char(n));out.append(s); }
// OpenSSH 7.1 on BB10 accepts PEM ECDSA keys; no ssh-keygen executable or RSA/SHA1 downgrade.
static QString generateKey(const QString &path) {
    EC_KEY *key=EC_KEY_new_by_curve_name(NID_X9_62_prime256v1);
    if(!key || EC_KEY_generate_key(key)!=1) { if(key)EC_KEY_free(key);return QString(); }
    BIO *bio=BIO_new(BIO_s_mem());
    if(!bio || PEM_write_bio_ECPrivateKey(bio,key,0,0,0,0,0)!=1) { if(bio)BIO_free(bio);EC_KEY_free(key);return QString(); }
    char *raw=0;long len=BIO_get_mem_data(bio,&raw);QFile file(path);
    if(!file.open(QIODevice::WriteOnly|QIODevice::Truncate)) { BIO_free(bio);EC_KEY_free(key);return QString(); }
    file.setPermissions(QFile::ReadOwner|QFile::WriteOwner);
    bool saved=file.write(raw,len)==len;file.close();BIO_free(bio);
    unsigned char point[65];size_t size=EC_POINT_point2oct(EC_KEY_get0_group(key),EC_KEY_get0_public_key(key),POINT_CONVERSION_UNCOMPRESSED,point,sizeof(point),0);
    EC_KEY_free(key);if(!saved || size!=65){file.remove();return QString();}
    QByteArray encoded;sshString(encoded,"ecdsa-sha2-nistp256");sshString(encoded,"nistp256");sshString(encoded,QByteArray(reinterpret_cast<char*>(point),65));
    return "ecdsa-sha2-nistp256 "+QString::fromLatin1(encoded.toBase64())+" workshop-phone";
}
static bool secretEqual(const QByteArray &a,const QByteArray &b) { unsigned int diff=a.size()^b.size();int n=qMax(a.size(),b.size());for(int i=0;i<n;i++)diff|=(i<a.size()?(unsigned char)a[i]:0)^(i<b.size()?(unsigned char)b[i]:0);return diff==0; }

Workshop::Workshop(ApiClient *api,QNetworkAccessManager *account,QObject *parent):QObject(parent),m_api(api),m_account(account),m_network(this),m_gateway(this),m_ssh(this),m_installer(this),m_launcher(this),m_pairPoll(this),m_installTimeout(this),m_expires(0),m_busy(false),m_connected(false),m_launchAfter(false),m_redirects(0),m_pairGeneration(0),m_reconnectRequested(false),m_installerAvailable(false),m_probeAt(0) {
    m_startPending=false;m_serverPolling=false;m_serverStatus=tr("Server sleeping");
    m_serverPoll.setInterval(2500);connect(&m_serverPoll,SIGNAL(timeout()),this,SLOT(pollServer()));
    connect(&m_launcher,SIGNAL(finished(int,QProcess::ExitStatus)),this,SLOT(launchFinished(int,QProcess::ExitStatus)));
    connect(&m_launcher,SIGNAL(error(QProcess::ProcessError)),this,SLOT(installerError(QProcess::ProcessError)));
    m_gateway.setProxy(QNetworkProxy::NoProxy);
    connect(&m_network,SIGNAL(finished(QNetworkReply*)),this,SLOT(finished(QNetworkReply*)));
#if defined(VARIANT_WORKSHOP)
    connect(&m_network,SIGNAL(sslErrors(QNetworkReply*,QList<QSslError>)),this,SLOT(sslErrors(QNetworkReply*,QList<QSslError>)));
#endif
    connect(&m_gateway,SIGNAL(newConnection()),this,SLOT(acceptConnection()));
    connect(&m_ssh,SIGNAL(finished(int,QProcess::ExitStatus)),this,SLOT(sshFinished(int,QProcess::ExitStatus)));
    connect(&m_ssh,SIGNAL(error(QProcess::ProcessError)),this,SLOT(sshError(QProcess::ProcessError)));
    connect(&m_installer,SIGNAL(error(QProcess::ProcessError)),this,SLOT(installerError(QProcess::ProcessError)));
    connect(&m_installer,SIGNAL(finished(int,QProcess::ExitStatus)),this,SLOT(installFinished(int,QProcess::ExitStatus)));
    connect(&m_pairPoll,SIGNAL(timeout()),this,SLOT(pollPairing()));m_pairPoll.setInterval(2500);
    connect(&m_installTimeout,SIGNAL(timeout()),this,SLOT(installTimeout()));m_installTimeout.setSingleShot(true);
    m_keyPath=QDir::homePath()+"/workshop-device.pem";
    m_status=tr("Choose a saved build.");m_connection=tr("Disconnected");
}
bool Workshop::controlReady(){if(!m_api->workshopApp() || !m_api->loggedIn()) {fail(tr("Sign in to your Workshop account."));return false;}QUrl url(m_api->baseUrl());if(url.scheme()!="https" || url.host().isEmpty()){fail(tr("Workshop is unavailable. Please try again later."));return false;}return true;}
QNetworkRequest Workshop::request(const QString &path){QUrl base(m_api->baseUrl());m_network.cookieJar()->setCookiesFromUrl(m_account->cookieJar()->cookiesForUrl(base),base);QNetworkRequest r(QUrl(m_api->baseUrl()+path));r.setRawHeader("Accept","application/json");return r;}
QNetworkReply *Workshop::send(const QString &path,const QString &kind,const QVariantMap &body,const QByteArray &method){QNetworkRequest r=request(path);r.setHeader(QNetworkRequest::ContentTypeHeader,"application/json");if(kind=="start_server")r.setRawHeader("Idempotency-Key",m_startKey.toLatin1());QNetworkReply *reply=method=="POST"?m_network.post(r,json(body)):method=="DELETE"?m_network.deleteResource(r):m_network.get(r);reply->setProperty("workshop",kind);QTimer::singleShot(kind=="upload_prepare"?600000:30000,reply,SLOT(abort()));return reply;}
void Workshop::startServer(){
    if(!controlReady()||serverStarting())return;
    QSettings settings(BRAND_SETTINGS_ORG,BRAND_SETTINGS_APP);m_startKey=settings.value("workshop/startRequestKey").toString();
    if(m_startKey.isEmpty()){unsigned char random[16];if(RAND_bytes(random,sizeof(random))!=1){m_serverStatus=tr("Could not prepare server start.");emit changed();return;}m_startKey="start-"+QString::fromLatin1(QByteArray(reinterpret_cast<char*>(random),sizeof(random)).toHex());settings.setValue("workshop/startRequestKey",m_startKey);settings.sync();if(settings.status()!=QSettings::NoError){m_serverStatus=tr("Could not save server start request.");emit changed();return;}}
    m_startPending=true;m_serverStatus=tr("Starting server…");emit changed();send("/api/workspace/start","start_server",QVariantMap(),"POST");
}
void Workshop::pollServer(){if(m_startJob.isEmpty()||m_serverPolling)return;m_serverPolling=true;send("/api/jobs/"+m_startJob,"server_job");}
void Workshop::setSelectedBuild(const QString &id){if(safeId(id)&&id!=m_selected){m_selected=id;emit changed();}}
void Workshop::refresh(){if(m_busy||m_uploadFile.isOpen()||m_installSocket)return;if(!controlReady())return;m_status=tr("Loading saved builds…");emit changed();send("/api/builds","builds");}
bool Workshop::installerReady() const {
    qint64 now=QDateTime::currentDateTimeUtc().toTime_t();
    if(m_probeAt && now-m_probeAt<10) return m_installerAvailable;
    m_probeAt=now;m_installerAvailable=false;
    if(QFileInfo("/pps/system/installer/upd/current").isWritable()){m_installerAvailable=true;return true;}
    // Same bounded capability probe as barinstall.sh. A disabled root-kit wrapper may still exist.
    QProcess probe;probe.start("/bin/sh",QStringList()<<"-c"<<"for p in /q/__upd /bin/__upd /bin/__root /base/bin/__root /bin/__pps /bin/__android_install /bin/__apps; do if [ -x \"$p\" ] && [ \"$(echo 'echo ok' | \"$p\" 2>/dev/null)\" = ok ]; then echo ready; exit 0; fi; done; exit 1");
    if(!probe.waitForFinished(1500)){probe.kill();probe.waitForFinished(200);return false;}
    m_installerAvailable=probe.exitCode()==0&&probe.readAllStandardOutput().trimmed()=="ready";
    return m_installerAvailable;
}
void Workshop::connectDevice(){if(!controlReady())return;if(m_ssh.state()!=QProcess::NotRunning){disconnectDevice();m_reconnectRequested=true;m_connection=tr("Closing the previous connection…");emit changed();return;}if(!installerReady()){m_connection=tr("The rooted installer is unavailable on this phone.");emit changed();return;}disconnectDevice();if(!m_gateway.listen(QHostAddress::LocalHost,0)){m_connection=tr("Could not open the local installer.");emit changed();return;}QString pub=generateKey(m_keyPath);if(pub.isEmpty()){m_gateway.close();m_connection=tr("Could not create a secure connection key.");emit changed();return;}m_connection=tr("Authorising connection…");emit changed();QVariantMap b;b["public_key"]=pub;send("/api/device-link","pair",b,"POST")->setProperty("generation",m_pairGeneration);}
void Workshop::disconnectDevice(){++m_pairGeneration;m_reconnectRequested=false;m_pairPoll.stop();m_connected=false;if(!m_pairing.isEmpty() && m_api->loggedIn() && QUrl(m_api->baseUrl()).scheme()=="https")send("/api/device-link?id="+QString::fromLatin1(QUrl::toPercentEncoding(m_pairing)),"revoke",QVariantMap(),"DELETE");m_pairing.clear();m_token.clear();m_expires=0;m_gateway.close();QList<QTcpSocket*> sockets=m_buffers.keys();for(int i=0;i<sockets.size();++i)sockets[i]->disconnectFromHost();m_ssh.kill();QFile::remove(m_keyPath);QFile::remove(QDir::homePath()+"/workshop-known-hosts");m_connection=tr("Disconnected");emit changed();}
void Workshop::reset(){m_serverPoll.stop();m_startJob.clear();m_startPending=false;m_serverPolling=false;m_serverStatus=tr("Server sleeping");disconnectDevice();if(m_upload)m_upload->abort();m_uploadFile.close();if(m_download)m_download->abort();if(m_installer.state()!=QProcess::NotRunning)m_installer.kill();if(m_launcher.state()!=QProcess::NotRunning)m_launcher.kill();m_builds.clear();m_selected.clear();m_package.clear();m_installedId.clear();m_file.close();if(!m_file.fileName().isEmpty())m_file.remove();m_busy=false;emit changed();}
void Workshop::pollPairing(){if(m_pairing.isEmpty())return;if(QDateTime::currentDateTimeUtc().toTime_t()>=m_expires){disconnectDevice();m_connection=tr("Connection expired. Connect again.");emit changed();return;}send("/api/device-link?id="+QString::fromLatin1(QUrl::toPercentEncoding(m_pairing)),"pair_status");}
void Workshop::sshFinished(int,QProcess::ExitStatus){if(m_reconnectRequested){m_reconnectRequested=false;connectDevice();return;}m_connected=false;if(!m_pairing.isEmpty()){m_pairPoll.stop();m_connection=tr("Connection stopped. Connect again.");emit changed();}}
void Workshop::installSelected(){if(!controlReady()||m_busy||m_uploadFile.isOpen()||m_installSocket)return;for(int i=0;i<m_builds.size();++i){QVariantMap b=m_builds[i].toMap();if(b.value("id").toString()==m_selected){startDownload(b);return;}}fail(tr("Choose a ready build first."));}
void Workshop::startDownload(const QVariantMap &build) {
    if(m_busy){fail(tr("An installation is already running."));return;}
    const qint64 size=build.value("size").toLongLong();
    const QString digest=build.value("sha256").toString().toLower();
    if(!safeId(build.value("id").toString()) || build.value("status").toString()!="ready" || size<1 || !m_downloadVerifier.begin(size) || !QRegExp("^[0-9a-f]{64}$").exactMatch(digest)) {
        fail(tr("This build has no verified download metadata or exceeds 256 MiB."));return;
    }
    m_file.close();if(!m_file.fileName().isEmpty())m_file.remove();
    struct statvfs space;
    const QByteArray home=QDir::homePath().toLocal8Bit();
    if(statvfs(home.constData(),&space)!=0 || uint64_t(space.f_bavail)*uint64_t(space.f_frsize)<uint64_t(size)+16*1024*1024) {
        fail(tr("Free space is too low to download this build. Make room and retry."));return;
    }
    m_busy=true;m_build=build;m_redirects=0;
    m_file.setFileName(QDir::homePath()+"/workshop-"+build.value("id").toString()+".bar.part");
    if(!m_file.open(QIODevice::WriteOnly|QIODevice::Truncate)){fail(tr("Could not save the build."));return;}
    m_file.setPermissions(QFile::ReadOwner|QFile::WriteOwner);
    m_status=tr("Downloading %1…").arg(build.value("name").toString());emit changed();
    QNetworkRequest r=request("/api/artifact?id="+QString::fromLatin1(QUrl::toPercentEncoding(build.value("id").toString())));
    m_download=m_network.get(r);m_download->setReadBufferSize(64*1024);m_download->setProperty("workshop","artifact");
    connect(m_download,SIGNAL(readyRead()),this,SLOT(artifactData()));QTimer::singleShot(900000,m_download,SLOT(abort()));
}
void Workshop::followDownload(const QUrl &url) {
    if(url.scheme()!="https"||url.host()!=QUrl(m_api->baseUrl()).host()||url.port(443)!=QUrl(m_api->baseUrl()).port(443)||!url.userInfo().isEmpty()||++m_redirects>3){fail(tr("The build download was not secure."));return;}
    QNetworkRequest r(url);m_download=m_network.get(r);m_download->setReadBufferSize(64*1024);m_download->setProperty("workshop","artifact");
    connect(m_download,SIGNAL(readyRead()),this,SLOT(artifactData()));QTimer::singleShot(900000,m_download,SLOT(abort()));
}
bool Workshop::consumeArtifact(QNetworkReply *reply) {
    const QVariant length=reply->header(QNetworkRequest::ContentLengthHeader);
    if(length.isValid() && length.toLongLong()!=m_build.value("size").toLongLong()) return false;
    while(reply->bytesAvailable()>0) {
        const QByteArray data=reply->read(64*1024);
        if(data.isEmpty() || !m_downloadVerifier.append(data.constData(),data.size()) || !m_file.isOpen() || m_file.write(data)!=data.size())return false;
    }
    return true;
}
void Workshop::artifactData() {
    QNetworkReply *r=qobject_cast<QNetworkReply*>(sender());if(!r||r!=m_download)return;
    if(r->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt()!=200)return;
    if(!consumeArtifact(r)){m_download=0;r->abort();fail(tr("The build download was incomplete or too large."));}
}
void Workshop::fail(const QString &message){m_status=message;m_busy=false;m_installTimeout.stop();m_file.close();if(!m_file.fileName().isEmpty()&&m_file.fileName().endsWith(".part"))m_file.remove();if(m_installSocket){QVariantMap b;b["ok"]=false;b["error"]=message;response(m_installSocket,502,b);m_installSocket=0;}emit changed();}
void Workshop::finished(QNetworkReply *reply){const QString kind=reply->property("workshop").toString();if(kind=="pair"&&reply->property("generation").toInt()!=m_pairGeneration){reply->deleteLater();return;}int code=reply->attribute(QNetworkRequest::HttpStatusCodeAttribute).toInt();if(kind=="artifact"){
    if(reply!=m_download){reply->deleteLater();return;}QVariant redir=reply->attribute(QNetworkRequest::RedirectionTargetAttribute);if(code>=300&&code<400&&!redir.isNull()){QUrl next=reply->url().resolved(redir.toUrl());reply->deleteLater();m_download=0;followDownload(next);return;}
    // Drain only this reply. QNetworkAccessManager finished may precede last readyRead.
    if(code==200 && !consumeArtifact(reply))code=502;
    m_download=0;m_file.close();unsigned char digest[SHA256_DIGEST_LENGTH];
    const bool verified=code==200 && reply->error()==QNetworkReply::NoError && m_downloadVerifier.finish(digest) && QString::fromLatin1(QByteArray(reinterpret_cast<char*>(digest),sizeof(digest)).toHex())==m_build.value("sha256").toString().toLower();
    reply->deleteLater();if(!verified){fail(tr("Build verification failed. Download again."));return;}
    QString path=m_file.fileName();QString complete=path;complete.chop(5);QFile::remove(complete);if(!m_file.rename(complete)){fail(tr("Could not commit the verified build."));return;}path=complete;m_status=tr("Installing verified build…");emit changed();m_package.clear();m_installer.setProcessChannelMode(QProcess::MergedChannels);m_installer.start("/bin/sh",QStringList()<<"app/native/assets/barinstall.sh"<<path);m_installTimeout.start(240000);return;
}
    QByteArray raw=reply->readAll();QVariantMap data=object(raw);bool ok=code>=200&&code<300&&reply->error()==QNetworkReply::NoError;reply->deleteLater();
    if(kind=="revoke")return;
    if(kind=="start_server"){
        m_startPending=false;
        if(!ok||!safeId(data.value("job_id").toString())){m_serverStatus=tr("Server start could not be confirmed. Retry safely.");emit changed();return;}
        m_startJob=data.value("job_id").toString();QSettings settings(BRAND_SETTINGS_ORG,BRAND_SETTINGS_APP);settings.remove("workshop/startRequestKey");m_startKey.clear();m_serverPoll.start();pollServer();emit changed();return;
    }
    if(kind=="server_status"){m_startPending=false;m_serverStatus=!ok?tr("Server status unavailable. Please retry."):data.value("ready").toBool()?tr("Server ready"):tr("Server sleeping. Start it when you need it.");emit changed();return;}
    if(kind=="server_job"){
        m_serverPolling=false;if(!ok){m_serverStatus=tr("Checking server connection…");emit changed();return;}
        QString state=data.value("status").toString();
        if(state=="done"){m_serverStatus=tr("Checking server status…");m_startJob.clear();m_serverPoll.stop();m_startPending=true;send("/api/workspace","server_status");}
        else if(state=="error"||state=="stopped"){m_serverStatus=tr("Server could not start. Please retry.");m_startJob.clear();m_serverPoll.stop();}
        else m_serverStatus=state=="restoring"?tr("Restoring your project…"):state=="queued"?tr("Waiting to start server…"):tr("Starting server…");
        emit changed();return;
    }
    if(kind=="upload_prepare") {
        if(!ok){m_uploadFile.close();fail(tr("Workshop could not prepare this upload. Please try again."));return;}
        QUrl base(m_api->baseUrl());QUrl url=base.resolved(QUrl(data.value("upload").toString()));QString id=data.value("upload_id").toString();
        if(url.scheme()!="https"||url.host()!=base.host()||url.port(443)!=base.port(443)||!url.path().startsWith("/api/workspace-transfer/")||!url.userInfo().isEmpty()||!safeId(id)||data.value("expires_at").toLongLong()<=qint64(QDateTime::currentDateTimeUtc().toTime_t())*1000) {m_uploadFile.close();fail(tr("The server returned an invalid upload grant."));return;}
        url.addQueryItem("name",m_uploadName);url.addQueryItem("upload_id",id);
        QNetworkRequest uploadRequest(url);uploadRequest.setHeader(QNetworkRequest::ContentTypeHeader,"application/octet-stream");uploadRequest.setHeader(QNetworkRequest::ContentLengthHeader,m_uploadFile.size());
        m_upload=m_network.post(uploadRequest,&m_uploadFile);m_upload->setProperty("workshop","upload");QTimer::singleShot(180000,m_upload,SLOT(abort()));m_status=tr("Uploading %1…").arg(m_uploadName);emit changed();return;
    }
    if(kind=="upload") {
        qint64 expected=m_uploadFile.size();m_upload=0;m_uploadFile.close();QString path=data.value("path").toString();
        if(!ok||data.value("size").toLongLong()!=expected||path.isEmpty()||path.contains("..")||path.contains('\n')||path.contains('\r')) {fail(tr("The attachment upload failed. Try again."));return;}
        m_status=tr("Attachment uploaded.");emit attachmentReady(path);emit changed();return;
    }
    if(!ok){if(kind=="pair"||kind=="pair_status"){m_connected=false;m_connection=tr("The secure connection could not be authorised.");if(kind=="pair_status")m_pairPoll.stop();emit changed();}else fail(tr("Could not reach Workshop. Please try again."));return;}
    if(kind=="builds"||kind=="gateway_builds"){m_builds=data.value("builds").toList();if(m_selected.isEmpty()&&!m_builds.isEmpty())m_selected=m_builds[0].toMap().value("id").toString();m_status=m_builds.isEmpty()?tr("No builds have been published yet."):tr("Choose a saved build.");emit changed();if(kind=="gateway_builds"){QString requested=m_pendingBuild;m_pendingBuild.clear();for(int i=0;i<m_builds.size();++i){QVariantMap build=m_builds[i].toMap();if(build.value("id").toString()==requested){startDownload(build);return;}}fail(tr("This build is unavailable in your Workshop account."));}return;}
    if(kind=="pair"){
        QString host=data.value("host").toString(),hostKey=data.value("host_key").toString(),user=data.value("user").toString();int port=data.value("port").toInt(),remote=data.value("remote_port").toInt();m_pairing=data.value("pairing_id").toString();m_token=data.value("token").toString();m_expires=data.value("expires_at").toLongLong();
        if(!safeId(m_pairing)||m_token.size()<24||user!="workshop-device"||host!=QUrl(m_api->baseUrl()).host()||port!=2222||remote<1024||remote>65535||!QRegExp("^(ssh-ed25519|ecdsa-sha2-nistp256) [A-Za-z0-9+/=]+$").exactMatch(hostKey)||m_expires<=QDateTime::currentDateTimeUtc().toTime_t()){disconnectDevice();m_connection=tr("Workshop returned an invalid connection grant.");emit changed();return;}
        QFile known(QDir::homePath()+"/workshop-known-hosts");if(!known.open(QIODevice::WriteOnly|QIODevice::Truncate)){disconnectDevice();return;}known.setPermissions(QFile::ReadOwner|QFile::WriteOwner);known.write(QString("[%1]:%2 %3\n%1 %3\n").arg(host).arg(port).arg(hostKey).toUtf8());known.close();
        QStringList args;args<<"-i"<<m_keyPath<<"-o"<<"IdentitiesOnly=yes"<<"-o"<<"StrictHostKeyChecking=yes"<<"-o"<<(QString("UserKnownHostsFile=")+known.fileName())<<"-o"<<"BatchMode=yes"<<"-o"<<"ConnectTimeout=15"<<"-o"<<"ServerAliveInterval=20"<<"-o"<<"ServerAliveCountMax=2"<<"-o"<<"ExitOnForwardFailure=yes"<<"-N"<<"-R"<<QString("127.0.0.1:%1:127.0.0.1:%2").arg(remote).arg(m_gateway.serverPort())<<"-p"<<QString::number(port)<<(user+"@"+host);
        QProcessEnvironment env=QProcessEnvironment::systemEnvironment();env.insert("HOME",QDir::homePath());env.insert("LD_LIBRARY_PATH","/usr/lib:/lib");m_ssh.setProcessEnvironment(env);m_ssh.setProcessChannelMode(QProcess::MergedChannels);m_ssh.start("app/native/assets/bin/ssh",args);m_connection=tr("Verifying SSH connection…");m_pairPoll.start();emit changed();return;
    }
    if(kind=="pair_status"&&data.value("pairing_id").toString()==m_pairing){m_connected=data.value("connected").toBool()&&m_ssh.state()==QProcess::Running;m_connection=m_connected?tr("Connected. Ask the agent to install a build."):tr("Verifying SSH connection…");emit changed();}
}
void Workshop::installFinished(int code,QProcess::ExitStatus exit){m_installTimeout.stop();QByteArray out=m_installer.readAll();if(exit!=QProcess::NormalExit||code!=0){fail(tr("The rooted installer could not install this build."));return;}QRegExp package("Package-Name: ([A-Za-z0-9_.-]+)");if(package.indexIn(QString::fromUtf8(out))>=0){m_package=package.cap(1);QRegExp packageId("Package-Id: ([A-Za-z0-9_.-]+)");if(packageId.indexIn(QString::fromUtf8(out))>=0)m_package+="."+packageId.cap(1);else m_package.clear();}m_installedId=m_build.value("id").toString();m_busy=false;m_status=tr("Installed. Open the app to test it.");emit changed();if(m_launchAfter){m_launchAfter=false;openInstalled();return;}if(m_installSocket){QVariantMap b;b["ok"]=true;b["pairing_id"]=m_pairing;b["build_id"]=m_installedId;b["installed"]=true;b["launched"]=false;response(m_installSocket,200,b);m_installSocket=0;}}
void Workshop::installTimeout(){m_installer.kill();m_launcher.kill();fail(tr("Device operation timed out. Check the rooted installer."));}
void Workshop::openInstalled(){if(!canOpen()||!QRegExp("^[A-Za-z0-9_.-]{1,360}$").exactMatch(m_package)){if(m_installSocket)fail(tr("Installed, but the application identity is unavailable."));return;}m_busy=true;m_status=tr("Opening app…");m_launcher.start("/bin/sh",QStringList()<<"app/native/assets/launchbar.sh"<<m_package);m_installTimeout.start(20000);emit changed();}
void Workshop::launchFinished(int code,QProcess::ExitStatus exit){m_installTimeout.stop();bool ok=exit==QProcess::NormalExit&&code==0;m_busy=false;m_status=ok?tr("App opened. Ready to test."):tr("Installed, but the app could not be opened.");if(m_installSocket){QVariantMap b;b["ok"]=ok;b["installed"]=true;b["launched"]=ok;b["build_id"]=m_installedId;b["pairing_id"]=m_pairing;response(m_installSocket,ok?200:502,b);m_installSocket=0;}emit changed();}
void Workshop::installerError(QProcess::ProcessError error){if(error==QProcess::FailedToStart)fail(tr("The rooted installer could not be started."));}
void Workshop::sshError(QProcess::ProcessError error){if(error==QProcess::FailedToStart){m_pairPoll.stop();m_connected=false;m_connection=tr("This build could not start SSH on the phone.");emit changed();}}

void Workshop::acceptConnection(){while(m_gateway.hasPendingConnections()){QTcpSocket *s=m_gateway.nextPendingConnection();if(m_buffers.size()>=4){s->disconnectFromHost();s->deleteLater();continue;}m_buffers[s]=QByteArray();connect(s,SIGNAL(readyRead()),this,SLOT(gatewayData()));connect(s,SIGNAL(disconnected()),this,SLOT(gatewayDisconnected()));QTimer::singleShot(1200000,s,SLOT(disconnectFromHost()));}}
void Workshop::gatewayDisconnected(){QTcpSocket *s=qobject_cast<QTcpSocket*>(sender());m_buffers.remove(s);if(m_installSocket==s)m_installSocket=0;if(s)s->deleteLater();}
void Workshop::response(QTcpSocket *socket,int code,const QVariantMap &body){if(!socket)return;QByteArray payload=json(body);QByteArray head="HTTP/1.1 "+QByteArray::number(code)+" "+(code==200?"OK":"Error")+"\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: "+QByteArray::number(payload.size())+"\r\n\r\n";socket->write(head+payload);socket->disconnectFromHost();m_buffers.remove(socket);}
void Workshop::gatewayData(){QTcpSocket *socket=qobject_cast<QTcpSocket*>(sender());if(!socket||!m_buffers.contains(socket))return;QByteArray &buf=m_buffers[socket];buf+=socket->readAll();QVariantMap error;error["ok"]=false;if(buf.size()>16384){error["error"]="request_too_large";response(socket,413,error);return;}int end=buf.indexOf("\r\n\r\n");if(end<0)return;QList<QByteArray> lines=buf.left(end).split('\n');QList<QByteArray> first=lines.value(0).trimmed().split(' ');QByteArray token;int length=0;bool invalid=false;for(int i=1;i<lines.size();++i){QByteArray l=lines[i].trimmed();int colon=l.indexOf(':');QByteArray name=l.left(colon).toLower(),value=l.mid(colon+1).trimmed();if(name=="x-workshop-pairing")token=value;if(name=="content-length"){bool ok=false;length=value.toInt(&ok);if(!ok||length<0||length>4096)invalid=true;}if(name=="transfer-encoding")invalid=true;}
    if(invalid){error["error"]="invalid_request";response(socket,400,error);return;}if(buf.size()<end+4+length)return;
    if(m_token.isEmpty()||m_pairing.isEmpty()||QDateTime::currentDateTimeUtc().toTime_t()>=m_expires||!secretEqual(token,m_token.toUtf8())){error["error"]="unauthorised";response(socket,401,error);return;}
    if(first.value(0)=="GET"&&first.value(1)=="/health"){QVariantMap b;b["ok"]=installerReady();b["installer_ready"]=installerReady();b["pairing_id"]=m_pairing;response(socket,200,b);return;}
    if(first.value(0)!="POST"||first.value(1)!="/install"){error["error"]="not_found";response(socket,404,error);return;}
    QVariantMap body=object(buf.mid(end+4,length));QString id=body.value("build_id").toString();if(m_busy||m_uploadFile.isOpen()||!safeId(id)){error["error"]=(m_busy||m_uploadFile.isOpen())?"busy":"invalid_build";response(socket,m_busy?409:400,error);return;}
    // Refresh authoritative ownership/metadata on every remote install, including freshly published builds.
    if(m_installSocket){error["error"]="busy";response(socket,409,error);return;}
    m_installSocket=socket;m_buffers.remove(socket);m_pendingBuild=id;m_launchAfter=body.value("launch").toBool();send("/api/builds","gateway_builds");
}

void Workshop::uploadAttachment(const QString &fileUrl) {
    if(!controlReady()) return;
    if(m_busy||m_installSocket){m_status=tr("Finish the current installation first.");emit changed();return;}
    if(m_uploadFile.isOpen()){m_status=tr("An attachment is already uploading.");emit changed();return;}
    QString path=fileUrl.startsWith("file://")?QUrl(fileUrl).toLocalFile():fileUrl;
    QFileInfo info(path);
    if(!info.isFile()||info.size()<1||info.size()>50*1024*1024){fail(tr("Choose a file up to 50 MiB."));return;}
    m_uploadFile.setFileName(path);
    if(!m_uploadFile.open(QIODevice::ReadOnly)){fail(tr("The attachment could not be read."));return;}
    m_uploadName=info.fileName();QVariantMap body;body["name"]=m_uploadName;body["size"]=info.size();m_status=tr("Starting the server for your attachment…");emit changed();
    send("/api/prepare","upload_prepare",body,"POST");
}

void Workshop::sslErrors(QNetworkReply *reply,const QList<QSslError> &errors) { workshopCorrectIPMismatch(reply,errors,m_api->baseUrl()); }
