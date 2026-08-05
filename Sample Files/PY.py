# import ctypes
# class mystack:
#     def __init__(self,n=20):
#         self.maxstack = n
#         self.stack= (ctypes.py_object*n)()
#         self.tos=-1
#     def push(self,item):
#         if self.tos== (self.maxstack-1):
#             print("OVERFLOW!!!")
#             return
#         self.tos+=1
#         self.stack[self.tos]=item
#     def pop(self):
#         if self.tos==-1:
#             print("UNDERFLOW!!!")
#             return
#         item=self.stack[self.tos]
#         self.tos -= 1  
#         return item
#     def display(self):
#         if self.tos == -1:
#             print("Stack is empty")
#         else:
#             print("Stack: ", end="")
#             for i in range(self.tos, -1, -1):
#                 print(self.stack[i], end=" ")
#             print()

    
# s=mystack(4)
# s.pop() #checks underflow
# s.push('a')
# s.push('b')
# s.push('c')
# s.push('d')
# s.push('e') #checks overflow
# s.display()
# print("POP 'd': ",s.pop()) # as it is on the top of stack
# s.display()

# class postfix:
#     def __init__(self):
#         self.stack=mystack()
#     def evaluate(self,exp):
#         self.exp=exp
#         for i in self.exp:
#             if isinstance(i, (int, float)):
#                 self.stack.push(i)
#             elif i == '+':
#                 self.b=self.stack.pop()
#                 self.a=self.stack.pop()
#                 self.stack.push(self.a+self.b)
#                 self.stack.display()
#             elif i=='-':
#                 self.b=self.stack.pop()
#                 self.a=self.stack.pop()
#                 self.stack.push(self.a-self.b)
#                 self.stack.display()
#             elif i=='*':
#                 self.b=self.stack.pop()
#                 self.a=self.stack.pop()
#                 self.stack.push(self.a*self.b)
#                 self.stack.display()
#             elif i=='/':
#                 self.b=self.stack.pop()
#                 self.a=self.stack.pop()
#                 self.stack.push(self.a/self.b)
#                 self.stack.display()
#             elif i=='^':
#                 self.b=self.stack.pop()
#                 self.a=self.stack.pop()
#                 self.stack.push(self.a**self.b)
#                 self.stack.display()
#         val=self.stack.pop()
#         print(val)
# P=postfix()
# P.evaluate([1,2,"-",4,5,"^",3,"*",2,2,2,"^","^","/","-"])

# def inf_to_pos(exp):
#     precedence={'+':1,'-':1,'*':2,'/':2,'^':3}
#     def isoperator(i):
#         return str(i) in "+-/*^"
#     def high_prec(op1,op2):
#         if op1 not in precedence or op2 not in precedence:
#             return False
#         return precedence[op1]>=precedence[op2]
#     stack=[]
#     postfix=[]
#     for i in exp:
#         if isinstance(i, (int,float)):
#             postfix.append(i)
#         elif isoperator(i):
#             while stack and stack[-1] != '(' and high_prec(stack[-1],i):
#                 postfix.append(stack.pop())
#             stack.append(i)
#         elif i=='(':
#             stack.append(i)
#         elif i==')':
#             while stack and stack[-1] != '(':
#                 postfix.append(stack.pop())
#             stack.pop()
#     while stack:
#         postfix.append(stack.pop())
#     return postfix
    
# postfix= inf_to_pos([2,'*','(',3,'+',4,')','/',5])
# print(postfix)

# def infix_eval(exp):
#     precedence = {'+':1,'-':1,'*':2,'/':2,'^':3,'(':0}

#     def operate(operator, operator_stack, operand_stack):
#         if operator == '(':
#             operator_stack.append(operator)
#             return
#         while operator_stack and precedence[operator] <= precedence[operator_stack[-1]] and operator_stack[-1] != '(':
#             topOp = operator_stack.pop()
#             b = operand_stack.pop()
#             a = operand_stack.pop()
#             if topOp == '+':
#                 result = a + b
#             elif topOp == '-':
#                 result = a - b
#             elif topOp == '*':
#                 result = a * b
#             elif topOp == '/':
#                 result = a / b
#             elif topOp == '^':
#                 result = a ** b
#             operand_stack.append(result)
#         operator_stack.append(operator)

#     # Main algorithm (OUTSIDE operate)
#     operator_stack = ['(']
#     operand_stack = []
#     exp = exp.strip() + ')'
#     i = 0

#     while i < len(exp):
#         ch = exp[i]
#         if ch.isdigit():
#             num = ""
#             while i < len(exp) and (exp[i].isdigit() or exp[i] == '.'):
#                 num += exp[i]
#                 i += 1
#             operand_stack.append(float(num))
#             continue
#         elif ch in precedence or ch in (')',):
#             if ch == ')':
#                 while operator_stack[-1] != '(':
#                     topOp = operator_stack.pop()
#                     b = operand_stack.pop()
#                     a = operand_stack.pop()
#                     if topOp == '+':
#                         result = a + b
#                     elif topOp == '-':
#                         result = a - b
#                     elif topOp == '*':
#                         result = a * b
#                     elif topOp == '/':
#                         result = a / b
#                     elif topOp == '^':
#                         result = a ** b
#                     operand_stack.append(result)
#                 operator_stack.pop()
#             else:
#                 operate(ch, operator_stack, operand_stack)
#         i += 1
#     return operand_stack[-1]


# infix = infix_eval("2+4*(3-7)/4")
# print(infix)

# def insertion_sort(arr):
#     for i in range(1,len(arr)):
#         key=arr[i]
#         j=i-1
#         while j>=0 and arr[j]>key:
#             arr[j+1]=arr[j]
#             j-=1
#         arr[j+1]=key
#     return arr

# arr=[2,4,6,3,1]
# print("Unsorted Array: ",arr)
# print("Sorted Array: ",insertion_sort(arr))

# def shell_sort(arr):
#     n=len(arr)
#     k=n//2
#     while k>0:
#         for i in range(k,n):
#             key=arr[i]
#             j=i
#             while j>=k and arr[j-k]>key:
#                 arr[j]=arr[j-k]
#                 j-=k
#             arr[j]=key
#         k//=2
#     return arr

# arr=[2,4,6,3,1]
# print("Unsorted Array: ",arr)
# print("Sorted Array: ",shell_sort(arr))

# class Queue:
#     def __init__(self,n):
#         self.maxlength=n
#         self.front=0
#         self.rear=n-1
#         self.elements=[None]*n
#     def addone(self,i):
#         return (i+1)%self.maxlength
#     def isempty(self):
#         return self.addone(self.rear)==self.front
#     def frontelement(self):
#         if self.isempty():
#             print("Queue is Empty")
#         else:
#             return self.elements[self.front]
#     def enqueue(self,x):
#         if self.addone(self.addone(self.rear))==self.front:
#             print("Queue is Full")
#         else:
#             self.rear=self.addone(self.rear)
#             self.elements[self.rear]=x
#     def dequeue(self):
#         if self.isempty():
#             print("Queue is Empty")
#         else:
#             self.front=self.addone(self.front)

# Q=Queue(4)
# Q.enqueue(5)
# Q.enqueue(3)
# Q.enqueue(2)
# print("Front element:", Q.frontelement())
# Q.dequeue()
# print("Front element after dequeue:", Q.frontelement())

# class Node:
#     def __init__(self,data=None):
#         self.data=data
#         self.next=None
# class Queue:
#     def __init__(self):
#         self.front=None
#         self.rear=None
#     def isempty(self):
#         return self.front is None
#     def enqueue(self,x):
#         newnode=Node(x)
#         if self.rear is None:
#             self.front=newnode
#             self.rear=newnode
#         else:
#             self.rear.next=newnode
#             self.rear=newnode
#     def dequeue(self):
#         if self.isempty():
#             print("Queue is empty")
#         else:
#             if self.front == self.rear:
#                 self.rear= None
#             self.front=self.front.next
#     def print(self):
#         if self.isempty():
#             print("Queue is empty")
#         else:
#             current=self.front
#             while current is not None:
#                 print(current.data,end=' ')
#                 current = current.next
#             print()

# Q=Queue()
# Q.enqueue(1)
# Q.enqueue(2)
# Q.enqueue(3)
# print("Initial Queue: ")
# Q.print()
# Q.dequeue()
# print("After dequeue: ")
# Q.print()
