# 픽스처: encoding 없는 open() 호출
import os

def read_config(path):
    f = open('config.txt')
    data = f.read()
    f.close()
    return data

def write_log(path, msg):
    out = open(path, 'w')
    out.write(msg)
    out.close()
