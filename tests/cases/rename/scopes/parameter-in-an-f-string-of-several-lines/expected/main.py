def show(renamed, second):
    return f'''
<b>{renamed}</b> {second} and {renamed}
 {str(renamed)}'''


assert show(1, 2) == "\n<b>1</b> 2 and 1\n 1"
