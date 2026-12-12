#!/usr/bin/env python3
"""Execute actual X509 SAN parser and callback with Qt transport doubles."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
 d=Path(tmp)
 for name,san in [('good','IP:69.10.41.70'),('wrong','IP:69.10.41.71'),('dns','DNS:69.10.41.70')]:
  subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=unrelated','-addext','subjectAltName='+san,'-keyout',str(d/'key'),'-out',str(d/(name+'.pem'))],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  subprocess.run(['openssl','x509','-in',str(d/(name+'.pem')),'-outform','DER','-out',str(d/(name+'.der'))],check=True)
 (d/'doubles').write_text(r'''
#ifndef DOUBLES
#define DOUBLES
#include <string>
#include <vector>
#include <fstream>
#include <iterator>
struct QString:std::string{QString(){}QString(const char*s):std::string(s){}bool isEmpty()const{return empty();}};
#define QLatin1String(x) QString(x)
#define Q_UNUSED(x) (void)x
struct QByteArray:std::string{const char*constData()const{return data();}};
struct QSslCertificate{QByteArray bytes;int id;QSslCertificate():id(0){}bool isNull()const{return !id;}QByteArray toDer()const{return bytes;}bool operator!=(const QSslCertificate&o)const{return id!=o.id;}};
struct QSslError{enum SslError{HostNameMismatch,CertificateExpired,CertificateUntrusted,SelfSignedCertificate,CertificateNotYetValid};SslError v;QSslCertificate c;QSslError(SslError a,QSslCertificate b):v(a),c(b){}SslError error()const{return v;}QSslCertificate certificate()const{return c;}};
template<class T>struct QList:std::vector<T>{bool isEmpty()const{return this->empty();}const T&at(int n)const{return std::vector<T>::at(n);}};
struct QUrl{QString s,h,u;int p;QString scheme()const{return s;}QString host()const{return h;}QString userInfo()const{return u;}int port()const{return p;}};
struct QSslConfiguration{QSslCertificate c;QSslCertificate peerCertificate()const{return c;}};
struct QNetworkReply{QUrl target;QSslConfiguration config;int ignored;QNetworkReply():ignored(0){target.s="https";target.h="69.10.41.70";target.p=8443;}QUrl url()const{return target;}QSslConfiguration sslConfiguration()const{return config;}void ignoreSslErrors(const QList<QSslError>&e){ignored=e.size();}};
#endif
''')
 for name in ['QNetworkReply','QSslConfiguration','QSslError','QUrl']:(d/name).write_text('#include "doubles"\n')
 (d/'test.cpp').write_text(r'''
#define VARIANT_WORKSHOP
#include "workshopssl.hpp"
#include <cassert>
#include <openssl/pem.h>
QSslCertificate load(const char*n){QSslCertificate c;c.id=1;std::ifstream f(n,std::ios::binary);c.bytes.assign(std::istreambuf_iterator<char>(f),std::istreambuf_iterator<char>());return c;}
void check(QNetworkReply&r,const QList<QSslError>&e,bool expected,const char*origin="https://69.10.41.70:8443"){r.ignored=0;workshopCorrectIPMismatch(&r,e,origin);assert(bool(r.ignored)==expected);}
int main(){QNetworkReply r;r.config.c=load("good.der");QSslCertificate leaf=r.config.c;QList<QSslError> e;e.push_back(QSslError(QSslError::HostNameMismatch,leaf));check(r,e,true);
 const char*bad[]={"wrong.der","dns.der"};for(int i=0;i<2;++i){r.config.c=load(bad[i]);check(r,e,false);}r.config.c=leaf;
 for(int i=1;i<=4;++i){QList<QSslError> mixed=e;mixed.push_back(QSslError((QSslError::SslError)i,leaf));check(r,mixed,false);}
 check(r,e,false,"https://other:8443");r.target.h="69.10.41.71";check(r,e,false);r.target.h="69.10.41.70";r.target.p=443;check(r,e,false);r.target.p=8443;r.target.u="evil";check(r,e,false);r.target.u="";
 QSslCertificate other=leaf;other.id=2;QList<QSslError> foreign;foreign.push_back(QSslError(QSslError::HostNameMismatch,other));check(r,foreign,false);
 QByteArray der=leaf.bytes;assert(!workshopExactIPSan((const unsigned char*)der.data(),der.size()-1));der+="junk";assert(!workshopExactIPSan((const unsigned char*)der.data(),der.size()));
 const unsigned char*p=(const unsigned char*)leaf.bytes.data();X509*x=d2i_X509(0,&p,leaf.bytes.size());int i=X509_get_ext_by_NID(x,NID_subject_alt_name,-1);assert(i>=0);assert(X509_add_ext(x,X509_get_ext(x,i),-1)==1);FILE*f=fopen("key","r");EVP_PKEY*k=PEM_read_PrivateKey(f,0,0,0);fclose(f);assert(X509_sign(x,k,EVP_sha256())>0);EVP_PKEY_free(k);int n=i2d_X509(x,0);std::vector<unsigned char> dup(n);unsigned char*out=&dup[0];i2d_X509(x,&out);assert(!workshopExactIPSan(&dup[0],n));X509_free(x);
}
''')
 prefix=Path('/opt/homebrew/opt/openssl@3')
 if not prefix.exists():prefix=Path('/usr/local/opt/openssl@3')
 args=['c++','-std=c++98','-Wno-deprecated-declarations','-I'+str(d),'-I'+str(root/'src')]
 if prefix.exists():args+=['-I'+str(prefix/'include'),'-L'+str(prefix/'lib'),'-Wl,-rpath,'+str(prefix/'lib')]
 subprocess.run(args+[str(d/'test.cpp'),'-lcrypto','-o',str(d/'test')],check=True)
 subprocess.run([str(d/'test')],cwd=d,check=True)
 generic=(d/'test.cpp').read_text().replace('#define VARIANT_WORKSHOP','').replace('check(r,e,true);','check(r,e,false);')
 (d/'generic.cpp').write_text(generic)
 subprocess.run(args+[str(d/'generic.cpp'),'-lcrypto','-o',str(d/'generic')],check=True)
 subprocess.run([str(d/'generic')],cwd=d,check=True)
print('PASS C++98 actual X509 parser/callback: exactIP+origin+leaf only; mixed CA/time failures, DNSspoof, wrongIP, duplicateSAN, malformedDER rejected. Qt validation itself requires integration/device proof.')
