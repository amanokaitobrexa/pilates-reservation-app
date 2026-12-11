from fizzbuzz import fizzbuzz

def test_fizzbuzz_multiple_of_15():
    assert fizzbuzz(15) == "FizzBuzz"
    assert fizzbuzz(30) == "FizzBuzz"

def test_fizzbuzz_multiple_of_3():
    assert fizzbuzz(3) == "Fizz"

def test_fizzbuzz_multiple_of_5():
    assert fizzbuzz(5) == "Buzz"

def test_fizzbuzz_other():
    assert fizzbuzz(1) == "1"


import pytest
from fizzbuzz import fizzbuzz

@pytest.mark.parametrize("n, expected", [
    (1, "1"),
    (3, "Fizz"),
    (5, "Buzz"),
    (15, "FizzBuzz"),
    (45, "FizzBuzz"),
    (7, "7"),
])
def test_fizzbuzz(n, expected):
    assert fizzbuzz(n) == expected