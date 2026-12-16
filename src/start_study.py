"""Desktop entry point with visible errors and opt-in offline diagnostics."""
import os,sys,traceback,json
from pathlib import Path
HERE=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
def error_hook(t,e,tb):
    s=''.join(traceback.format_exception(t,e,tb))
    try:(HERE/'study_error.log').write_text(s,encoding='utf8')
    except OSError:pass
    if '--selftest' in sys.argv or '--smoke' in sys.argv:return
    from PyQt5.QtWidgets import QApplication,QMessageBox
    app=QApplication.instance() or QApplication(sys.argv)
    QMessageBox.critical(None,'运行失败','无法加载程序或数据。请保持程序目录完整。\n'+str(e))
def main():
    sys.excepthook=error_hook
    if '--selftest' in sys.argv:
        from study_engine import StudyEngine
        from study_vision import BUNDLE,load
        rec=StudyEngine()
        result={'rows':len(load(BUNDLE/'atlas.json')),'models':{},'outputs':[]}
        for k,v in rec.heads.items():result['models'][k]=len(v['ids'])
        paths=sys.argv[sys.argv.index('--selftest')+1:] or [str(BUNDLE/'atlas/0.jpg')]
        for f in paths:
            d=rec.predict(f);d.pop('preview')
            result['outputs'].append(d)
        (HERE/'study_selftest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
        return 0
    from study_app import main as gui
    return gui()
if __name__=='__main__':sys.exit(main())
