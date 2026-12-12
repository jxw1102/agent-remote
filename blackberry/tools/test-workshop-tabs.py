#!/usr/bin/env python3
"""Exercise actual top-tab selector/load guards; audit persistent QML ownership."""
from pathlib import Path
import re,subprocess,tempfile,json
root=Path(__file__).resolve().parents[1]
main=(root/'assets/WorkshopMain.qml').read_text();panel=(root/'assets/WorkshopPanel.qml').read_text();aux=(root/'assets/WorkshopAuxPage.qml').read_text()
def block(text,needle):
 pos=text.index('{',text.index(needle));depth=1;end=pos+1
 while depth:
  if text[end]=='{':depth+=1
  elif text[end]=='}':depth-=1
  end+=1
 return text[pos+1:end-1]
select=block(main,'function showWorkshopTab(tab)');load=block(panel,'function ensureLoaded()');auth=block(panel,'onSignedInChanged:')
assert re.search(r'^TabbedPane\s*{',main,re.M)
assert all('id: '+name in main for name in ['chatTab','buildsTab','deviceTab','chatNav'])
assert len(re.findall(r'^    Tab\s*{',main,re.M))==3
assert 'showTabsOnActionBar: false' in main and 'peekEnabled: false' in main
assert not re.search(r'push\(|pop\(|create|destroy|refresh',select)
assert 'createWorkshopPage' not in main and 'page.nav.pop' not in aux
assert 'onTabChanged:' not in panel and 'panel.tab = ' not in panel
assert 'nav: chatNav' in main and 'nav: nav' not in main
js=r'''
const assert=require('assert'),vm=require('vm');
const transcript={draft:'keep this draft',scroll:671,session:'native-session-unchanged'};
const stack=[{home:true},transcript],picker={selected:'build-7'},device={connected:true};
const chatTab={content:{stack}},buildsTab={content:{picker}},deviceTab={content:device};
let calls=0;
const c=vm.createContext({chatTab,buildsTab,deviceTab,activeTab:chatTab,ready:true,selectedTab:false,tab:'builds',api:{loggedIn:false},signedIn:false,requestedBuilds:false,workshop:{refresh(){calls++;}}});
vm.runInContext('function selectTab(tab){'+SELECT+'}\nfunction ensureLoaded(){'+LOAD+'}\nfunction signedInChanged(){'+AUTH+'}',c);
c.selectedTab=true;c.ensureLoaded();assert.equal(calls,0,'must not fetch before login');
c.api.loggedIn=true;c.signedIn=true;c.signedInChanged();assert.equal(calls,1,'first authorized active Builds loads');
for(let i=0;i<20;i++)for(const tab of ['device','chat','builds']){c.selectTab(tab);c.selectedTab=tab==='builds';if(c.selectedTab)c.ensureLoaded();}
assert.equal(calls,1,'repeated top-tab switches do not refresh or rebuild');
assert.strictEqual(c.chatTab.content.stack,stack);assert.strictEqual(stack[1],transcript);assert.deepStrictEqual(transcript,{draft:'keep this draft',scroll:671,session:'native-session-unchanged'});
assert.strictEqual(c.buildsTab.content.picker,picker);assert.equal(picker.selected,'build-7');assert.strictEqual(c.deviceTab.content,device);assert.equal(device.connected,true);
c.api.loggedIn=false;c.signedIn=false;c.signedInChanged();c.api.loggedIn=true;c.signedIn=true;c.signedInChanged();assert.equal(calls,2,'new authorized session can load once');
c.api=null;c.requestedBuilds=false;c.ensureLoaded();assert.equal(calls,2,'unbound/generic context does not fetch');
console.log('PASS: persistent pane references/draft/scroll/session/picker/device state survive tab cycles; authorized first-load guard and re-login work without repeat tab fetches');
'''
js=js.replace('SELECT',json.dumps(select)).replace('LOAD',json.dumps(load)).replace('AUTH',json.dumps(auth))
with tempfile.TemporaryDirectory() as tmp:
 p=Path(tmp)/'tabs.cjs';p.write_text(js);subprocess.run(['node',str(p)],check=True)
print('PASS: static ownership uses three persistent Tabs, one chat navigation stack and no top-tab Page navigation')
