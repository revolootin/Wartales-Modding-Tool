"""A ready text for the title screen: when data.cdb is not the game's, the game says there that some files are damaged. A mod can
say what is really going on instead. The first line is the greeting; %s is the name of the mod."""

TEXTS = {
    'en': ('Welcome!', 'The mod <b>%s</b> is active, so some of the game data is not the original.',
           'If something goes wrong, take the res1.pak file out of the game folder and verify the integrity of the game files on Steam before you report it to the developers.'),
    'fr': ('Bienvenue !', "Le mod <b>%s</b> est actif : certaines données du jeu ne sont donc pas celles d'origine.",
           "En cas de problème, retirez le fichier res1.pak du dossier du jeu et vérifiez l'intégrité des fichiers du jeu sur Steam avant de le signaler aux développeurs."),
    'pt-BR': ('Boas-vindas!', 'O mod <b>%s</b> está ativo, por isso alguns dados do jogo não são os originais.',
              'Se algo der errado, tire o arquivo res1.pak da pasta do jogo e verifique a integridade dos arquivos do jogo na Steam antes de relatar o problema aos desenvolvedores.'),
    'es': ('¡Te damos la bienvenida!', 'El mod <b>%s</b> está activo, por lo que algunos datos del juego no son los originales.',
           'Si algo sale mal, quita el archivo res1.pak de la carpeta del juego y verifica la integridad de los archivos del juego en Steam antes de informar del problema a los desarrolladores.'),
    'de': ('Willkommen!', 'Die Mod <b>%s</b> ist aktiv, daher sind einige Spieldaten nicht original.',
           'Falls etwas schiefgeht, nehmt die Datei res1.pak aus dem Spielordner und überprüft die Integrität der Spieldateien auf Steam, bevor Ihr das Problem den Entwicklern meldet.'),
    'pl': ('Witaj!', 'Mod <b>%s</b> jest aktywny, dlatego część danych gry nie jest oryginalna.',
           'Jeśli coś pójdzie nie tak, usuń plik res1.pak z folderu gry i sprawdź spójność plików gry na Steam, zanim zgłosisz problem twórcom.'),
    'ru': ('Добро пожаловать!', 'Мод <b>%s</b> активен, поэтому некоторые данные игры отличаются от оригинальных.',
           'Если что-то пойдёт не так, уберите файл res1.pak из папки игры и проверьте целостность файлов игры в Steam, прежде чем сообщать о проблеме разработчикам.'),
    'ko': ('환영합니다!', '모드 <b>%s</b>이(가) 활성화되어 있어 일부 게임 데이터가 원본과 다릅니다.',
           '문제가 발생하면 개발사에 신고하기 전에 게임 폴더에서 res1.pak 파일을 빼고 Steam에서 게임 파일의 무결성을 확인하시기 바랍니다.'),
    'zh': ('欢迎！', '模组 <b>%s</b> 已启用，因此部分游戏数据并非原版。', '如果出现问题，请先从游戏文件夹中移走 res1.pak 文件，并在 Steam 上验证游戏文件的完整性，然后再向开发者反馈。'),
}


def text(lang, mod):
    hi, on, wrong = TEXTS.get(lang) or TEXTS['en']
    return '\n'.join((hi, on % mod.replace('<', '').replace('>', '').replace('%', ''), wrong))
