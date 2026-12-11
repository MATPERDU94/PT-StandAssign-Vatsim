# PT-StandAssign-Vatsim
Projeto para o desenvolvimento de um sistema de atribuição automática de stands ao tráfego aéreo em fase de aproximação.

Este é um projeto pessoal, que tem como objetivo aprender desenvolvimento de software e aproveitar o tempo dedicado ao estudo para contribuir para organizações como, neste caso, a VATSIM Portugal.


## Como correr

Na primeira vez, o `run.py` cria o `venv/` e instala o `src/requirements.txt` sozinho. Depois só volta a instalar quando esse ficheiro mudar.

```bash
python3 run.py           # sistema normal
python3 run.py --teste   # modo de teste (atribuições simuladas)
```

## Envio por Hoppie (telex)

O `hoppie_sender.py` arranca com o `run.py` e envia a cada piloto um telex com o stand atribuído.
Sem configuração, fica em simulação e não envia nada.

1. Copia `hoppie_config.example.json` para `hoppie_config.json` (na raiz; este ficheiro é ignorado pelo Git).
2. Em `logon`, põe o teu código pessoal do Hoppie (também pode vir da variável de ambiente `HOPPIE_LOGON`).
3. Em `callsigns_permitidos`, põe o(s) teu(s) callsign(s) de teste. Com `enviar_a_todos` a `false`, só esses recebem.
4. Deixa `modo_simulacao` a `true` para ver em `logs/hoppie.log` o que seria enviado; muda para `false` para enviar a sério.

Para testar o envio na hora: `python3 src/backend/hoppie_sender.py --enviar-teste PT320 S37` (mostra a resposta do Hoppie).

Cada callsign recebe o telex uma só vez por stand (se o stand mudar, recebe outro). Tudo fica registado em
`data/lppr_hoppie_enviados.csv` (ou `data/lppr_hoppie_teste_enviados.csv` com `--teste`).
A estação de envio é `PTSTAND`, para não ocupar o callsign `LPPR` que os controladores usam no CPDLC.

## Estrutura do repositório

```
.streamlit/    configuração do Streamlit (tem de ficar na raiz)
data/          CSVs de stands e aeronaves (os ficheiros gerados ficam aqui, ignorados pelo Git)
docs/          documento técnico e cartas do aeródromo (docs/cartas/)
src/
  backend/     motor: radar VATSIM, ocupação e atribuição de stands
  frontend/    dashboard Streamlit
  requirements.txt  dependências Python (instaladas pelo run.py)
run.py         arranca tudo (motor + envio Hoppie + dashboard)
hoppie_config.example.json  modelo da configuração do Hoppie
```


# Plano por etapas: stands automáticos no Porto (LPPR)


## Etapa 1: Preparar o ambiente (1 dia)
- <mark>Instalar o Python e o VS Code.</mark>
- <mark>Pedir o código Hoppie.</mark>
- <mark>Criar uma pasta para o projeto, com Git se quiser manter o histórico.</mark>
- <mark>Escrever um pequeno programa que descarrega o feed da VATSIM e mostra os pilotos que chegam a LPPR.</mark>
- Alterar no vatsim_lppr_loop.py o REFRESH_RATE de 15 s para 300 s.

## Etapa 2: Construir a base de dados de stands do Porto (3 a 7 dias)
- <mark>Obter a lista de stands no AIP Portugal (carta de estacionamento de LPPR).</mark>
- <mark>Registar as coordenadas de cada stand (OpenStreetMap ou QGIS).</mark>
- <mark>Para cada stand, anotar a categoria máxima (L, M, H) e a companhia preferencial, se existir.</mark>
- <mark>Guardar tudo num CSV e verificá-lo visualmente num mapa.</mark>

## Etapa 3: Determinar a categoria das aeronaves (1 dia)
- <mark>Criar uma tabela que converta o tipo ICAO em L, M ou H.</mark>
- Decidir o que acontece com um tipo desconhecido (por exemplo, classificá-lo como médio, ou não enviar nada).
- <mark>Completar a tabela à medida que se fazem testes.</mark>

## Etapa 4: Detetar os controladores online (1 dia)
- <mark>Ler a lista de controladores do feed da VATSIM.</mark>
- <mark>Considerar que o sistema está ativo se não houver nenhum controlador `LPPR_` do tipo Delivery, Ground ou Tower.</mark>
- <mark>Adicionar um atraso de 2 a 3 ciclos antes de qualquer mudança de estado, para evitar idas e voltas.</mark>

## Etapa 5: Escrever o motor de atribuição (3 a 5 dias)
- <mark>Selecionar as aeronaves em aproximação a LPPR.</mark>
- <mark>Escolher o stand: compatível com a categoria, livre, com prioridade para a companhia.</mark>
- <mark>Guardar em memória os stands reservados e libertá-los quando o piloto se desliga.</mark>
- <mark>Tratar os casos-limite: nenhum stand livre, stand que fica ocupado antes da chegada.</mark>
- <mark>Numa primeira fase, mostrar as atribuições no ecrã sem enviar nada.</mark>

## Etapa 6: Ligar o envio via Hoppie (1 a 2 dias)
- <mark>Enviar o telex uma única vez por aeronave.</mark>
- <mark>Tratar os erros de envio (a rede Hoppie nem sempre é fiável).</mark>
- <mark>Escrever um registo (log) de tudo o que é enviado, para perceber as decisões.</mark>


===================================================
===================================================


## Etapa 7: Testar (1 a 2 semanas)
- Testar com os seus próprios voos para LPPR, com vários tipos de aeronave.
- Pedir a alguns amigos que voem para o Porto para ver o sistema em situação real.
- Verificar: stands coerentes, sem duplicados, suspensão quando um controlador se liga.

## Etapa 8: Contactar a vACC Portugal (em paralelo, desde a etapa 2)
- Apresentar o projeto e o princípio «ativo apenas sem ATC».
- Pedir os dados de stands e a opinião deles sobre as posições a ter em conta.
- Pedir a sua aprovação antes de qualquer abertura ao público.

## Etapa 9: Implementação (conforme a aprovação)
- Pôr o programa a correr continuamente (PC, Raspberry Pi ou VPS).
- Anunciá-lo aos pilotos, com uma forma de reportar problemas.
- Acompanhar os primeiros dias e depois corrigir.

## Etapa 10: Expansão (mais tarde)
- Adicionar Lisboa, Faro e Madeira copiando a estrutura: um CSV por aeroporto.
- Se a vACC o desejar, adicionar opções (pedido de stand pelo piloto, visualização para os controladores).

## Ordem de prioridade se faltar tempo
As etapas 1, 2, 5 e 6 formam o núcleo do projeto. A etapa 8 deve começar cedo, porque as respostas da vACC podem mudar as suas escolhas.
