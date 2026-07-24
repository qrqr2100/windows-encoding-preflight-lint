# 픽스처: encoding 명시된 open() 호출
def read_config(path):
    f = open('config.txt', encoding='utf-8')
    data = f.read()
    f.close()
    return data

def write_log(path, msg):
    out = open(path, 'w', encoding='utf-8')
    out.write(msg)
    out.close()
