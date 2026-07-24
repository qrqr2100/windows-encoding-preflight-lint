# 픽스처: 오탐 방지 확인용 (os.fdopen / 메서드 open)
import os

def wrap_fd(fd):
    f = os.fdopen(fd, 'r')
    return f

def reopen(path):
    return open(path, encoding='utf-8')

class MyReader:
    def open(self, path):
        return open(path, encoding='utf-8')

reader = MyReader()
reader.open('data.txt')
