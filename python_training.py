n = 7

if n % 2 == 0:
    print("偶数")
else:
    print("奇数")

from fizzbuzz import fizzbuzz

for i in range(1, 31):
    if i % 15 == 0:
        print("FizzBuzz")
    elif i % 3 == 0:
        print("Fizz")
    elif i % 5 == 0:
        print("Buzz")
    else:
        print(i)

for i in range(1, 10):
    for j in range(1, 10):
        print(f"{i}x{j}={i * j}")

nums = [34, 7, 92, 15, 60]

maximum = nums[0]
minimum = nums[0]
for n in nums:
    if n > maximum:
        maximum = n
    if n < minimum:
        minimum = n

print(maximum, minimum)  # 92 7

text = "apple banana apple orange banana apple"

counts = {}
for word in text.split():
    counts[word] = counts.get(word, 0) + 1

print(counts)  # {'apple': 3, 'banana': 2, 'orange': 1}