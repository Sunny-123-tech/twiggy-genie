"""Local launcher. Wait until this instance has booted before opening the UI."""
import threading
import webbrowser
import time
import uvicorn

def main():
    server=uvicorn.Server(uvicorn.Config("twiggy.app:app",host="127.0.0.1",port=8000,access_log=False))
    def open_once():
        for _ in range(300):
            if server.started:
                webbrowser.open("http://127.0.0.1:8000")
                break
            time.sleep(.1)
    threading.Thread(target=open_once,daemon=True).start()
    server.run()
if __name__=="__main__":
    main()
