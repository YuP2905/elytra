# luigi has no type information. This is the only name that this project uses.
# luigi 没有类型信息. 这是本项目唯一用到的名称.
from multiprocessing import Process


class TaskProcess(Process):
    task: object
