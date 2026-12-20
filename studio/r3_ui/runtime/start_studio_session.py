"""Open a new, explicitly chosen file before starting the verified, unmodified Logger."""
import argparse,hashlib,signal,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
from live_logger import Logger,execute,read_matrix,signal_interrupt
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('new_output_directory',type=Path)
    a.add_argument('--test-refusal',action='store_true',help='local model test only: omit one received virtual reply terminator')
    arg=a.parse_args()
    signal.signal(signal.SIGTERM,signal_interrupt)
    try:
        verified=read_matrix(ROOT/'Motronic_405_Workbench_Engine_Mode_Matrix_v1.zip')
        out=arg.new_output_directory.resolve()
        out.mkdir(mode=0o700,exist_ok=False)
        with (out/'events.jsonl').open('x',encoding='utf-8',newline='\n') as events:
            print(f"В Studio → Логгер → Живой R3 выбери файл\n{out/'events.jsonl'}",flush=True)
            print("После подтверждения доступа к файлу нажми Enter здесь.",flush=True)
            if sys.stdin.readline()=='':
                print("Запуск отменён: подтверждения в терминале не было.",file=sys.stderr,flush=True)
                return 2
            return execute(out,verified,Logger(events,sys.stdout,'rpm',arg.test_refusal))
    except KeyboardInterrupt:return 130
    except (ValueError,OSError) as e:
        print(f"Сеанс не запущен: {e}",file=sys.stderr,flush=True)
        return 2
if __name__=='__main__':raise SystemExit(main())
