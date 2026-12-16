import uvicorn

from atguigu.config.settings import settings

if __name__ == '__main__':
    # 0.0.0.0   18080
    uvicorn.run("atguigu.api.app:app", host=settings.app_host, port=settings.app_port , reload=True)
