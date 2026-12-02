```
└──task_tracker_up - пользовательская часть  
    ├── index.html - русифицированная версия интерфейса 
    ├── install.py - установщик 
    ├── task_tracker.py - основной скрипт для передачи записей из локальной бд 
    ├── task_tracker.service - служба, активирующая task_tracker.py 
    └──task_tracker.timer - таймер, запускающий task_tracker.service каждый день в 16 часов

```

**Установка:**  
    ```python3 <путь к папке task_tracker_up>/task_tracker_up/install.py```


**Открыть трекер можно из терминала командой:**  
    ```fastrep-ui```
