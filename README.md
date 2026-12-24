# Organizador de Backup Familiar de Fotos e Vídeos

Projeto em Python containerizado com **Docker** (otimizado para **Windows + Docker Desktop**) para **validar, deduplicar, organizar e padronizar** arquivos de fotos e vídeos de backups familiares (como Google Drive / Google Takeout), **sem nunca modificar ou apagar os arquivos originais**.

---

## O que o projeto faz

1. **Segurança em primeiro lugar (somente leitura):**
   - A pasta de entrada é montada em `/data/input:ro` (somente leitura). Seus arquivos originais nunca são alterados ou removidos.
   - O modo **`DRY_RUN=true` (simulação)** vem ativado por padrão: simula todo o processo e gera o relatório CSV completo antes de você copiar qualquer arquivo.

2. **Validação real de integridade:**
   - **Fotos** (`.jpg`, `.jpeg`, `.png`, `.heic`, `.heif`, `.webp`, `.gif`, `.bmp`, `.tiff`): validadas com `Pillow` + `pillow-heif`.
   - **Vídeos** (`.mp4`, `.mov`, `.avi`, `.mkv`, `.3gp`, `.m4v`): validados estruturalmente com `ffprobe`.
   - Arquivos com 0 bytes, truncados ou corrompidos vão para `output/Corrompidos/`.

3. **Deduplicação segura (SHA-256 em streaming):**
   - Calcula o `SHA-256` em blocos de 1 MB (sem estourar memória em vídeos grandes).
   - Quando dois ou mais arquivos são idênticos byte a byte, a **1ª ocorrência** é organizada normalmente em `output/YYYY/` (ou `output/Sem_Data/`), e apenas as **ocorrências extras** são copiadas para `output/Duplicatas/` com sufixos `_dup1`, `_dup2`, etc.
   - No relatório CSV, cada duplicata registra o caminho do original em `input/` (`duplicata_de`) e se estava na mesma pasta ou em pasta diferente (`localizacao_duplicata`). Nenhum arquivo é descartado automaticamente.

4. **Extração de data e regra de desempate (1990 até hoje):**
   - Compara a **data extraída do nome do arquivo** (regex para `YYYYMMDD`, `YYYY-MM-DD`, `YYYY_MM_DD`, `IMG-YYYYMMDD-WAxxxx`, `VID_YYYYMMDD_HHMMSS`, `PXL_YYYYMMDD_...`, ou ano isolado `YYYY`) com a **data dos metadados** (`exiftool`: `DateTimeOriginal`, `CreateDate`, `MediaCreateDate`, `TrackCreateDate`).
   - **Regra:**
     - Apenas uma fonte válida → usa a fonte disponível (`APENAS_NOME` ou `APENAS_METADATA`).
     - Ambas válidas → usa a **data do nome do arquivo** (`NOME_ARQUIVO`), **exceto** se a **data dos metadados for mais antiga**, caso em que vence a dos metadados (`METADATA_MAIS_ANTIGO`).
     - Nenhuma válida → copia para `output/Sem_Data/` (`NENHUMA`).

5. **Planilha de regras por pasta (`regras_pastas.csv`):**
   - Você pode editar `regras_pastas.csv` direto no **Excel** (sem precisar dar rebuild no Docker):
     - **`ANO_NA_PASTA`** (ativo por padrão): quando o nome da pasta em `input/` contém um ano válido (ex.: `Sony/Dinarte 2012/...` ou `14.12.17 foto/...`) diferente do ano do arquivo/metadata, prioriza o ano da pasta (útil para câmeras com data errada).
     - **`CONTER_TEXTO`**: regras específicas como `Orlando` → ano `2013`.
   - Por padrão (`alterar_metadata=NAO`), os casos que caem na planilha são apenas copiados e renomeados para a pasta do ano destino **sem alterar o EXIF/metadata** do arquivo.

6. **Estrutura de saída e padronização:**
   - Fotos e vídeos ficam juntos, organizados apenas por ano: `output/YYYY/`
   - Data completa (ou mês/dia): `YYYY-MM-DD_HH-MM-SS_<hash_6chars>.<ext>`
   - Apenas ano: `YYYY-00-00_<nome_sanitizado>_<hash_6chars>.<ext>`
   - Na cópia final, grava a data escolhida nos metadados via `exiftool -overwrite_original` e sincroniza a data de modificação do sistema de arquivos (`os.utime`). Eventuais limitações de formatos exóticos são registradas como aviso no CSV sem impedir a cópia.

---

## Estrutura do projeto

```text
projetoFotos/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── README.md
├── input/                  # Coloque aqui (ou aponte via .env) o backup original
├── output/                 # Destino dos arquivos organizados + relatorio_execucao.csv
├── src/
│   ├── config.py           # Constantes, extensões e AppConfig
│   ├── models.py           # Dataclasses e enums
│   ├── validator.py        # Validação real (Pillow/HEIF e ffprobe)
│   ├── hasher.py           # SHA-256 em chunks
│   ├── date_extractor.py   # Regex de nomes, leitura exiftool e desempate
│   ├── metadata_writer.py  # Escrita exiftool e sincronização os.utime
│   ├── naming.py           # Padronização de nomes e controle de colisões
│   ├── reporter.py         # Geração do CSV UTF-8 BOM (compatível com Excel)
│   ├── organizer.py        # Pipeline principal com tqdm e logging
│   └── main.py             # CLI e variáveis de ambiente
└── tests/
    └── test_organizer.py   # Testes unitários e end-to-end
```

---

## Pré-requisitos no Windows

1. **Docker Desktop para Windows** instalado e em execução (com WSL 2 habilitado).
2. Terminal **PowerShell** (ou Windows Terminal) aberto na pasta do projeto.

---

## Passo a passo de uso no Windows

### 1. Prepare as pastas de entrada e saída

Você tem duas opções:

- **Opção A (mais simples — padrão):** copie ou mova seus arquivos de teste para a pasta `.\input\` dentro deste projeto. O resultado sairá em `.\output\`.
- **Opção B (apontar para outro disco/pasta no Windows, ex.: `D:\BackupGoogleDrive`):**
  1. Copie `.env.example` para `.env`:
     ```powershell
     Copy-Item .env.example .env
     ```
  2. Edite o `.env` usando **barras normais (`/`)**:
     ```env
     DRY_RUN=true
     HOST_INPUT_DIR=D:/BackupGoogleDrive/Fotos
     HOST_OUTPUT_DIR=D:/FotosOrganizadas
     ```

### 2. Rode primeiro em modo simulação (`DRY-RUN`, padrão)

Construa a imagem e execute a simulação:

```powershell
docker compose up --build
```

Nesse modo:
- **Nenhum arquivo de foto/vídeo é copiado.**
- Toda a validação, detecção de duplicatas, cálculo de datas e destino planejado são simulados.
- O relatório é gravado em `.\output\relatorio_execucao.csv` (ou no `HOST_OUTPUT_DIR` configurado).

### 3. Confira o relatório CSV

Abra `output\relatorio_execucao.csv` no **Microsoft Excel**, LibreOffice Calc ou VS Code (o arquivo é salvo em `UTF-8 com BOM` para exibir acentos corretamente no Excel do Windows).

Colunas geradas:
| Coluna | Descrição |
|---|---|
| `caminho_origem` | Caminho do arquivo original dentro de `/data/input` |
| `caminho_destino` | Caminho planejado/gravado dentro de `/data/output` |
| `status` | `ORGANIZADO`, `DUPLICATA`, `SEM_DATA`, `CORROMPIDO` ou `ERRO` |
| `data_nome_arquivo` | Data detectada no nome do arquivo |
| `data_metadata` | Data detectada nos metadados (`exiftool`) |
| `data_escolhida` | Data final aplicada após a regra de desempate |
| `regra_aplicada` | `NOME_ARQUIVO`, `METADATA_MAIS_ANTIGO`, `APENAS_METADATA`, `APENAS_NOME`, `ANO_PASTA`, `REGRA_PLANILHA` ou `NENHUMA` |
| `sha256` | Hash SHA-256 do arquivo válido |
| `duplicata_de` | Caminho em `/data/input` da 1ª ocorrência mantida (preenchido nas duplicatas) |
| `localizacao_duplicata` | `MESMA_PASTA`, `PASTA_DIFERENTE` ou `MESMA_E_DIFERENTE` |
| `observacao` | Motivo de corrupção, caminhos das duplicatas encontradas ou avisos de metadados |

### 4. Execute a organização real (copiando os arquivos)

Depois de revisar o relatório da simulação, escolha **uma** das formas abaixo:

- **Forma A — via arquivo `.env` (recomendado):**
  Altere `DRY_RUN=false` no seu `.env` e rode:
  ```powershell
  docker compose up --build
  ```

- **Forma B — via flag de linha de comando (sem editar `.env`):**
  ```powershell
  docker compose run --rm organizador --no-dry-run
  ```

- **Para forçar simulação a qualquer momento via CLI:**
  ```powershell
  docker compose run --rm organizador --dry-run
  ```

---

## Executando os testes automatizados no container

Para rodar a suíte completa de testes unitários e de integração (incluindo `Pillow`, `ffprobe` e `exiftool`) dentro do container:

```powershell
docker compose run --rm --entrypoint pytest organizador -v
```
