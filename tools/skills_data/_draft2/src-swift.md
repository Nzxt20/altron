# область: конспект Swift book (CC BY 4.0)


### опционалы-if-let-guard-swift
name: Optionals: if let, guard, ??
keys: optional, опционал, nil, if let, guard let, force unwrap, nil-coalescing
desc: Опционал хранит либо значение типа, либо nil; его безопасно распаковывают.
when: Значение может отсутствовать: Int("abc"), поиск в словаре.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/thebasics/ (CC BY 4.0)
steps:
1. Тип с вопросом: Int? — число или nil. Без значения по умолчанию var становится nil.
2. nil нельзя присвоить обычному типу: ошибка компиляции.
3. if let n = x { } — привязка; короткая запись if let x { }; через запятую можно несколько условий.
4. guard let: переменная доступна в коде после guard.
5. x ?? 0 — запасное значение.
errors:
- x! на значении, которое может быть nil.
- Вложенные if let вместо guard.
check:
- Каждое обращение к опционалу обрабатывает оба случая.
- В коде нет лишних !.

### closures-замыкания-swift
name: Замыкания (closures)
keys: closure, замыкание, trailing closure, $0, escaping, autoclosure
desc: Замыкание — безымянный блок кода, запоминающий переменные места создания.
when: Передаёшь действие в sorted, map, обработчик завершения.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/closures/ (CC BY 4.0)
steps:
1. { (a: String, b: String) -> Bool in return a > b }; in отделяет заголовок от тела.
2. Типы выводятся; return опускают; аргументы — $0, $1.
3. Последнее замыкание выносят за скобки: names.sorted { $0 > $1 }.
4. Замыкание меняет захваченные переменные; оно — ссылочный тип.
5. Вызываемое после возврата из функции помечай @escaping.
6. Захват экземпляра замыканием в его свойстве, даёт цикл ссылок: разрывай списком захвата.
errors:
- Нет @escaping у сохраняемого: ошибка компиляции.
- Сильный захват self.
check:
- Нет цикла, deinit вызывается.
- Код компилируется.


### структуры-против-классов-swift
name: Struct или class
keys: struct, class, структура или класс, value type, reference type, значение и ссылка, копирование
desc: Структуры копируются при присваивании, классы передаются по ссылке.
when: Выбираешь тип для модели данных.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/classesandstructures/ (CC BY 4.0)
steps:
1. Оба умеют свойства, методы, subscript, init, расширения и протоколы.
2. Только у классов: наследование, приведение типов во время выполнения, deinit, подсчёт ссылок.
3. Структуры и enum — типы-значения: при присваивании и передаче копируются.
4. Массивы, словари и строки тоже типы-значения; копия откладывается до изменения.
errors:
- Ждать копии от класса: изменение видно по всем ссылкам.
- Делать классом простую модель данных.
check:
- Изменение копии структуры не трогает оригинал.
- Для класса можно объяснить, зачем нужна ссылка.

### протоколы-требования-swift
name: Протоколы
keys: protocol, протокол, conform, требования, get set, mutating, static
desc: Протокол описывает набор свойств и методов, которые обязан реализовать тип.
when: Нужен общий интерфейс для разных типов.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/protocols/ (CC BY 4.0)
steps:
1. protocol FullyNamed { var fullName: String { get } } — тип принимает протокол после двоеточия.
2. У класса суперкласс пишется перед протоколами через запятую.
3. Требование { get set } нельзя выполнить константой или вычисляемым свойством только для чтения; { get } подходит любое свойство.
4. Требования к свойствам объявляются через var; требования типа — с static.
errors:
- Выполнить { get set } через let.
- Забыть mutating для struct.
check:
- Тип компилируется как соответствующий протоколу.
- Реализация по умолчанию работает.

### дженерики-generics-swift
name: Generics: универсальный код
keys: generics, дженерики, обобщённые функции, <T>, type constraint, Equatable, Hashable
desc: Дженерик пишется один раз для любого типа с заданными ограничениями.
when: Одна и та же функция копируется под Int, String, Double.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/generics/ (CC BY 4.0)
steps:
1. Функция: func swapTwoValues<T>(_ a: inout T, _ b: inout T); T — параметр типа.
2. Тип выводится по аргументам, значения обоих аргументов должны быть одного типа T.
3. Обобщённый тип: struct Stack<Element>.
4. Ограничение: <T: Equatable> или <T: SomeClass>; через запятую несколько параметров.
5. Ключ Dictionary обязан быть Hashable.
errors:
- Сравнивать == у T без ограничения.
- Путать обобщённые типы с Any.
check:
- Функция работает с Int и String без копий.
- Нарушение ограничения даёт ошибку компиляции.

### ошибки-throws-try-catch-swift
name: Ошибки: throws, try, do-catch
keys: error handling, throws, try, try?, try!, do catch, swift ошибки
desc: Функция может бросить ошибку; вызов помечается try и обрабатывается.
when: Операция может не удаться: файл, сеть, ввод.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/errorhandling/ (CC BY 4.0)
steps:
1. Ошибка — значение, обычно enum, соответствующее Error; бросай через throw.
2. Функцию объявляй throws после параметров; при возвращаемом типе throws стоит перед стрелкой ->.
3. Вызов бросающей функции помечай try.
4. do { try ... } catch SomeError.case { } catch { } — обработка по образцам; в общем catch доступна error.
5. try? даёт опционал вместо ошибки; try! — крэш при ошибке.
errors:
- try! на ошибке, которая реально возможна.
- Пустой catch.
check:
- Каждый try обработан или проброшен.
- Известные случаи ловятся отдельными catch.

### async-await-task-swift
name: async/await и задачи
keys: async, await, async let, task group, withTaskGroup, Task, отмена задачи
desc: async-функции приостанавливаются в await, а async let и группы запускают работу параллельно.
when: Нужно загрузить несколько вещей параллельно или не блокировать UI.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/concurrency/ (CC BY 4.0)
steps:
1. Объявляй func f() async (или async throws); вызывай с await (и try).
2. await — возможная точка приостановки, пока она ждёт, работает другой код.
3. Последовательные await идут по одному; для параллели: async let a = f() и затем await a.
4. Динамическое число задач — withTaskGroup (с ошибками — withThrowingTaskGroup).
errors:
- Серия await подряд, когда нужна параллель.
- Игнорировать отмену в долгой задаче.
check:
- Задачи идут одновременно, итог собирается.
- При отмене работа прекращается.

### акторы-mainactor-sendable-swift
name: Акторы, @MainActor, Sendable
keys: actor, актор, mainactor, sendable, изоляция, гонка данных
desc: Актор пускает к изменяемым данным по очереди, без гонок.
when: Задачи меняют общие данные или работают с UI.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/concurrency/ (CC BY 4.0)
steps:
1. actor заставляет код ждать очереди к изменяемым данным.
2. Данные актора безопасно читать только из кода, изолированного тем же актором.
3. Главный актор защищает данные UI; без конкурентности всё идёт на нём.
4. @MainActor закрепляет функцию за главным актором; он близок к главному потоку, но не равен ему.
5. Через границы передавай Sendable: значение-тип с sendable-полями или тип без изменяемого состояния.
errors:
- Тяжёлая работа на главном акторе.
- Несинхронизированный класс между задачами.
check:
- Нет ошибок изоляции.
- Интерфейс отзывчив.


### безопасность-памяти-swift
name: Безопасность памяти: монопольный доступ
keys: memory safety, exclusive access, конфликт доступа, inout, mutating, overlapping access
desc: Swift не допускает перекрывающегося доступа к одному месту, если есть запись.
when: Ошибка overlapping или simultaneous accesses.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/memorysafety/ (CC BY 4.0)
steps:
1. Запись требует монопольного доступа к памяти на время операции.
2. Конфликт: два доступа к одному месту, один запись, времена пересекаются.
3. Мгновенный доступ не пересекается; долгие бывают у inout и mutating-методов.
4. В одном потоке будет ошибка компиляции или выполнения.
5. Способов исправить несколько, ответы разные: выбирай осознанно.
errors:
- Одна переменная в два inout.
- Ждать неопределённого поведения вместо ошибки.
check:
- Ошибка про доступ исчезла.
- Результат не зависит от порядка.


### arc-weak-unowned-swift
name: ARC: weak и unowned
keys: arc, retain cycle, цикл ссылок, weak, unowned, утечка памяти, [weak self]
desc: ARC освобождает объект, когда на него нет сильных ссылок; циклы нужно разрывать.
when: Объект не освобождается, deinit не вызывается.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/automaticreferencecounting/ (CC BY 4.0)
steps:
1. Два объекта с сильными ссылками друг на друга не освободятся: утечка.
2. weak — когда другой объект может умереть раньше; он опционален и ARC сам ставит его в nil.
3. unowned — когда другой объект живёт столько же или дольше; не опционален, nil не ставится.
4. unowned используй только если уверен, что объект жив: иначе ошибка.
errors:
- Двусторонние сильные ссылки родитель-ребёнок.
- unowned на объект, который может исчезнуть.
check:
- deinit печатается при обнулении ссылок.
- Память не растёт в Instruments.

### enum-и-pattern-matching-swift
name: Enum и сопоставление с образцом
keys: enum, перечисление, associated values, rawValue, CaseIterable, switch, pattern matching
desc: Enum хранит один из вариантов, switch проверяет их все.
when: Состояние или результат бывает одним из нескольких видов.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/enumerations/ (CC BY 4.0)
steps:
1. Случаи могут нести связанные значения разных типов: case upc(Int, Int, Int, Int), case qrCode(String).
2. Альтернатива — значения по умолчанию (raw values), например Character.
3. : CaseIterable даёт allCases.
4. switch по enum обязан быть исчерпывающим: пропущенный case не компилируется.
errors:
- default скрывает новые случаи.
- Путать связанные значения и raw values.
check:
- При новом case компилятор требует обновить switch.
- allCases покрывает все варианты.

### property-wrappers-и-lazy-swift
name: Property wrappers и lazy
keys: property wrapper, @propertyWrapper, wrappedValue, lazy, свойство-обёртка, observers
desc: Обёртка выносит логику get/set в отдельный тип.
when: Одно правило повторяется в многих свойствах.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/properties/ (CC BY 4.0)
steps:
1. struct, enum или class с @propertyWrapper и свойством wrappedValue.
2. Применяй: @TwelveOrLess var height: Int; доступ идёт через wrappedValue.
3. Обёртка хранится как _height; её хранилище делай private.
4. Значение = 1 вызывает init(wrappedValue:); аргументы в скобках — другой init.
5. lazy var считается при первом обращении.
errors:
- Нет init(wrappedValue:) при начальном значении.
- Хранилище обёртки публично.
check:
- Значение ограничено правилом обёртки.
- lazy создан при первом использовании.


### макросы-swift
name: Макросы Swift
keys: macro, макрос, freestanding, attached, #function, @OptionSet, раскрытие макроса
desc: Макрос на этапе компиляции превращает короткую запись в код.
when: Нужно убрать шаблонный повторяющийся код.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/macros/ (CC BY 4.0)
steps:
1. Два вида: freestanding — вызывается с #, например #function; attached — с @, меняет объявление.
2. Freestanding может вернуть значение или выполнить действие при компиляции, как #warning.
3. Attached добавляет код: метод, конформанс; пример @OptionSet генерирует константы и соответствие протоколу.
4. Вход и результат макроса проверяются компилятором на корректность Swift.
errors:
- Передавать макросу не тот тип аргумента.
- Использовать макрос там, где хватит функции.
check:
- Раскрытый код компилируется и соответствует ожиданию.
- Исходник короче ручной версии.

### контроль-доступа-swift
name: Контроль доступа
keys: access control, open, public, internal, fileprivate, private, package
desc: Шесть уровней доступа скрывают детали реализации.
when: Пишешь библиотеку или прячешь внутренности типа.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/accesscontrol/ (CC BY 4.0)
steps:
1. open и public — виден и снаружи модуля; open только для классов и разрешает наследование и переопределение снаружи.
2. package — внутри пакета.
3. internal — внутри модуля; это уровень по умолчанию.
4. fileprivate — в своём файле; private — в своём объявлении и его расширениях в том же файле.
5. public-переменную нельзя объявить типом с меньшим доступом.
errors:
- Всё public без причины.
- Public-свойство с private-типом.
check:
- Снаружи модуля видно только нужное.
- Нет ошибок видимости типов.

### opaque-types-some-any-swift
name: Opaque types: some и any
keys: some, any, opaque type, непрозрачный тип, some View, boxed protocol, existential
desc: some прячет конкретный тип результата, но компилятор его знает.
when: Функция возвращает значение через протокол, например some Shape.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/opaquetypes/ (CC BY 4.0)
steps:
1. func makeTrapezoid() -> some Shape: тип выбирает реализация функции.
2. Противоположность дженерикам, где тип выбирает вызывающий.
3. Opaque-тип сохраняет идентичность типа.
4. Boxed protocol type (any Shape) хранит любой подходящий тип и тип известен только во время выполнения.
5. Оба способа скрывают детали на границе модуля.
errors:
- Вернуть из some два разных типа.
- Использовать any там, где нужен some.
check:
- Функция компилируется и скрывает реализацию.
- Вызывающий не зависит от конкретного типа.

### расширения-extensions-swift
name: Extensions
keys: extension, расширение, добавить метод, computed property, convenience init, расширить тип, swift extension
desc: Extension добавляет типу новые возможности без наследования.
when: Нужно дополнить чужой или встроенный тип.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/extensions/ (CC BY 4.0)
steps:
1. extension SomeType { ... } добавляет вычисляемые свойства, методы, subscript, вложенные типы и инициализаторы.
2. Нельзя переопределять существующее.
3. Нельзя добавлять хранимые свойства и наблюдатели к существующим.
4. Для класса можно convenience-инициализатор, но не назначенный и не deinit.
5. Метод значения-типа, меняющий self, помечай mutating.
errors:
- Пытаться добавить хранимое свойство.
- Ждать переопределения метода.
check:
- Новый метод вызывается у экземпляров типа.
- Код компилируется без переопределений.

### коллекции-массив-set-словарь-swift
name: Массивы, Set, словари
keys: array, set, dictionary, массив swift, множество, словарь, коллекции
desc: Три коллекции: упорядоченный массив, неупорядоченный набор уникальных значений и словарь.
when: Храню набор значений и выбираю нужную коллекцию.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/collectiontypes/ (CC BY 4.0)
steps:
1. Array — упорядочен, индексы с нуля; индекс вне диапазона — ошибка выполнения.
2. Set — уникальные значения без порядка; Dictionary — пары ключ-значение без порядка.
3. Тип элементов фиксирован: неверный тип не вставишь.
4. Присвоенные var коллекции можно менять, let — нельзя.
5. isEmpty — короткая проверка count == 0; вставка insert(_:at:), удаление remove(at:).
errors:
- Обращаться по индексу count.
- Ждать порядка от Set и словаря.
check:
- Нет краша по индексу.
- Тип коллекции выбран под задачу.

### строки-characters-unicode-swift
name: Строки и Character
keys: string, character, строка swift, unicode, grapheme cluster, многострочная строка
desc: String — значение из символов Unicode; Character — один видимый символ.
when: Считаешь длину, режешь строки, пишешь многострочный текст.
src: https://docs.swift.org/swift-book/documentation/the-swift-programming-language/stringsandcharacters/ (CC BY 4.0)
steps:
1. Многострочная строка — в тройных кавычках; отступ закрывающих отрезается у всех строк.
2. #"...\n..."# — спецсимволы не действуют.
3. String строится из скаляров Unicode (21 бит); Character — графемный кластер из одного или нескольких скаляров.
4. é бывает одним скаляром или «e» с акцентом: для Character это один символ.
5. String — тип-значение.
errors:
- Ждать s[0] у String.
- Считать длину байтами.
check:
- count даёт видимые символы.
- Переводы строк сохранены.
