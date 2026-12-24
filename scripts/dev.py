"""Development server with optional npm-compatible flags."""
import argparse
import uvicorn
ap=argparse.ArgumentParser()
ap.add_argument("--host",default="127.0.0.1")
ap.add_argument("--port",type=int,default=8000)
ap.add_argument("--strictPort",action="store_true")
args=ap.parse_args()
uvicorn.run("twiggy.app:app",host=args.host,port=args.port,access_log=False)
