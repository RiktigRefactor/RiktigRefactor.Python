class Target:
    OWNER = "main"


from user import *

assert Target.OWNER == "main"
print(Target.OWNER, get())
