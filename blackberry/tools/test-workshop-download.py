#!/usr/bin/env python3
"""Exercise the production BAR streaming verifier over a real local HTTP socket."""
import hashlib,http.server,pathlib,shlex,subprocess,tempfile,threading,urllib.request
root=pathlib.Path(__file__).resolve().parents[1]
source=r'''
#include "workshopdownload.hpp"
#include <cstdio>
#include <cstdlib>
#include <cstring>
int main(int argc,char **argv) {
 WorkshopDownloadVerifier check;
 if(argc!=3 || !check.begin(strtoull(argv[1],0,10))) return 2;
 char bytes[65536];size_t n;
 while((n=fread(bytes,1,sizeof(bytes),stdin))>0)if(!check.append(bytes,n))return 3;
 unsigned char digest[SHA256_DIGEST_LENGTH];if(!check.finish(digest))return 4;
 char hex[65];for(int i=0;i<32;i++)sprintf(hex+2*i,"%02x",digest[i]);
 return strcmp(hex,argv[2])?5:0;
}
'''
chunk=b'w'*65536
class Handler(http.server.BaseHTTPRequestHandler):
 size=0
 def do_GET(self):
  self.send_response(200);self.send_header('Content-Length',str(self.size));self.end_headers()
  try:
   for offset in range(0,self.size,len(chunk)):self.wfile.write(chunk[:min(len(chunk),self.size-offset)])
  except (BrokenPipeError,ConnectionResetError):pass
 def log_message(self,*args):pass
with tempfile.TemporaryDirectory() as tmp:
 p=pathlib.Path(tmp);src=p/'verify.cpp';src.write_text(source);exe=p/'verify'
 flags=shlex.split(subprocess.check_output(['pkg-config','--cflags','--libs','openssl'],text=True))
 subprocess.run(['c++','-std=c++98','-Wno-deprecated-declarations','-I'+str(root/'src'),str(src),'-o',str(exe),*flags],check=True)
 server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
 threading.Thread(target=server.serve_forever,daemon=True).start()
 def digest(size):
  h=hashlib.sha256()
  for offset in range(0,size,len(chunk)):h.update(chunk[:min(len(chunk),size-offset)])
  return h.hexdigest()
 def case(actual,announced,wanted,expected):
  Handler.size=actual
  process=subprocess.Popen([str(exe),str(announced),wanted],stdin=subprocess.PIPE)
  with urllib.request.urlopen('http://127.0.0.1:'+str(server.server_port)) as response:
   try:
    while True:
     data=response.read(65536)
     if not data:break
     process.stdin.write(data)
   except BrokenPipeError:pass
  try:process.stdin.close()
  except BrokenPipeError:pass
  result=process.wait();assert result==expected,(actual,announced,result,expected)
 case(1024*1024,1024*1024,digest(1024*1024),0)
 case(1024*1024,1024*1024-1,digest(1024*1024),3)
 case(1024*1024-1,1024*1024,digest(1024*1024),4)
 case(1024*1024,1024*1024,'0'*64,5)
 case(0,256*1024*1024+1,'0'*64,2)
 case(256*1024*1024,256*1024*1024,digest(256*1024*1024),0)
 server.shutdown()
print('PASS: real HTTP streaming exact 256MiB/hash, excess, truncation, corruption, announced over-limit; 64KiB buffers')
