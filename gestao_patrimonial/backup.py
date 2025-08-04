import zipfile
import os

def zip_backup(projeto_path, nome_zip):
    # Caminho completo do backup no Desktop
    destino = os.path.join('/Users/ottaviodelucca/Desktop', nome_zip)

    with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(projeto_path):
            # Ignorar pastas indesejadas
            if any(p in root for p in ['venv', '__pycache__', '.git', '.idea']):
                continue
            for file in files:
                if file.endswith('.pyc') or file.endswith('.log'):
                    continue
                caminho_completo = os.path.join(root, file)
                caminho_relativo = os.path.relpath(caminho_completo, projeto_path)
                zipf.write(caminho_completo, caminho_relativo)

        # Incluir db.sqlite3 se existir na raiz do projeto
        sqlite_path = os.path.join(projeto_path, 'db.sqlite3')
        if os.path.exists(sqlite_path):
            zipf.write(sqlite_path, 'db.sqlite3')

# ✅ Exemplo de uso:
zip_backup(
    '/Users/ottaviodelucca/PycharmProjects/pythonProject2',  # Caminho do projeto
    'backup_completo.zip'  # Nome do arquivo ZIP no Desktop
)
