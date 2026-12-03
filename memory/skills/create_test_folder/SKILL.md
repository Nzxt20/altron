---
name: create_test_folder
description: Создать папку с файлом и тестом
version: 1
---

1. Открой терминал
2. Перейди в нужную директорию: `cd ~/Altron-code`
3. Создай папку: `mkdir sonnettest`
4. Перейди в папку: `cd sonnettest`
5. Создай файл `calc.py` и добавь в него функцию сложения:
   ```python
   def add(a, b):
       return a + b
   ```
6. Создай файл `test_calc.py` и напиши тест:
   ```python
   import unittest
   from calc import add

   class TestAdd(unittest.TestCase):
       def test_add(self):
           self.assertEqual(add(2, 3), 5)

   if __name__ == '__main__':
       unittest.main()
   ```
7. Запусти тест: `python test_calc.py`
8. Проверь, что тест прошёл успешно
9. Убедись, что папка `sonnettest` существует
10. Убедись, что файлы `calc.py` и `test_calc.py` есть в папке
11. Убедись, что тест запустился и выдал `OK`
12. Проверь, что всё сделано без ошибок

Проверка: Папка `sonnettest` с файлами `calc.py` и `test_calc.py` существует, тест запустился и прошёл успешно.
