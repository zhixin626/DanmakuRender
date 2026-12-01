import os
import shutil


class move:
    @staticmethod
    def move(src, dst, mkdir=True, **kwargs):
        if not dst:
            raise ValueError('移动路径不能为空')
        if not os.path.exists(dst):
            if mkdir:
                os.makedirs(dst)
            else:
                raise ValueError(f'Path not exists: {dst}')
        return shutil.move(src, dst)
