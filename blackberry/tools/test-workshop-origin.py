#!/usr/bin/env python3
"""Execute actual Workshop loadProfiles branch against hostile saved settings."""
from pathlib import Path
import tempfile,subprocess
root=Path(__file__).resolve().parents[1]
cpp=(root/'src/apiclient.cpp').read_text()
branch=cpp.split('void ApiClient::loadProfiles()\n{',1)[1].split('    QString raw = settings.value("profiles").toString();',1)[0]
login=(root/'assets/LoginSheet.qml').read_text()
assert 'serverField' not in login and 'baseUrl' not in login and 'setWorkshopServer' not in login
assert 'baseUrl' in (root/'assets/SettingsSheet.qml').read_text(), 'generic configuration removed'
assert 'return false;' in (root/'src/workshop_device.cpp').read_text().split('bool ApiClient::setWorkshopServer',1)[1].split('void ApiClient::onWorkshopAttachment',1)[0]
for method in ['saveProfile','deleteProfile','activateProfile','switchProfile','setProfileEnabled']:
 body=cpp.split('void ApiClient::'+method,1)[1].split('#endif',1)[0]
 assert '#if defined(VARIANT_WORKSHOP)' in body and 'return;' in body,method
prefix=r'''
#include <string>
#include <map>
#include <vector>
#include <cassert>
#include "brand.hpp"
struct QString:std::string{QString(){}QString(const char*s):std::string(s){}QString(const std::string&s):std::string(s){}QString toString()const{return *this;}};
#define QLatin1String(x) QString(x)
using QVariantMap=std::map<std::string,QString>;
std::map<std::string,QString> saved;
struct QSettings{QSettings(const char*,const char*){}QString value(const char*k){return saved[k];}void remove(const char*k){saved.erase(k);}};
struct Profiles:std::vector<QVariantMap>{void append(const QVariantMap&p){push_back(p);}};
struct ApiClient{Profiles m_profiles;int m_activeProfile;QString m_baseUrl,m_token,m_provider;QString normalizeBaseUrl(QString s){while(!s.empty()&&s.back()=='/')s.pop_back();return s;}void persistProfiles(){saved["baseUrl"]=m_baseUrl;}void loadProfiles();};
void ApiClient::loadProfiles(){
'''
suffix=r'''
}
int main(){
 ApiClient client;QVariantMap hostile;hostile["baseUrl"]="https://other.example";client.m_profiles.append(hostile);client.m_activeProfile=91;client.m_token="legacy-token";
 saved["baseUrl"]="https://other.example";saved["session"]="foreign-session";client.loadProfiles();
 assert(client.m_profiles.size()==1&&client.m_activeProfile==0);assert(client.m_baseUrl=="https://69.10.41.70:8443");assert(client.m_profiles[0]["baseUrl"]==client.m_baseUrl);assert(client.m_token.empty());assert(!saved.count("session"));
 saved["session"]="same-origin-session";client.loadProfiles();assert(saved["session"]=="same-origin-session");
 saved["baseUrl"]="http://workshop.haricot.space";client.loadProfiles();assert(!saved.count("session"));assert(client.m_baseUrl=="https://69.10.41.70:8443");
}
'''
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp);(p/'test.cpp').write_text(prefix+branch+suffix)
 subprocess.run(['c++','-std=c++11','-DVARIANT_WORKSHOP','-I'+str(root/'src'),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
 subprocess.run([str(p/'test')],check=True)
 # Generic branding remains independently configurable, with no Workshop default.
 (p/'generic.cpp').write_text('#include "brand.hpp"\n#include <cstring>\nint main(){return std::strcmp(BRAND_DEFAULT_URL,"");}\n')
 subprocess.run(['c++','-DVARIANT_UNIFIED','-I'+str(root/'src'),str(p/'generic.cpp'),'-o',str(p/'generic')],check=True);subprocess.run([str(p/'generic')],check=True)
print('PASS: actual loadProfiles branch ignores hostile stored URL/profile, isolates old cookies, retains same-origin session; no URL login input; Workshop mutation guards; generic configuration retained')
