def show(first, second):  # |first
    return f'''
<b>{first}</b> {second} and {first}
 {str(first)}'''


assert show(1, 2) == "\n<b>1</b> 2 and 1\n 1"
