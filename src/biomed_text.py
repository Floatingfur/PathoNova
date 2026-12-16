"""Biomedical text embeddings for exam labels. All weights stay local."""
import numpy as np
import torch
from torch import nn
from transformers import BertConfig,BertModel,BertTokenizer
from gross_labels import prompts
from encode_gross import BIO,readbio,CACHE,OUT,BUNDLE,save,load
from study_vision import norm
@torch.no_grad()
def run():
    torch.set_num_threads(3)
    state=readbio()
    part={k[len('text.transformer.'):]:v for k,v in state.items() if k.startswith('text.transformer.')}
    n=part['embeddings.word_embeddings.weight'].size(0)
    tokenizer=BertTokenizer.from_pretrained(str(BIO),local_files_only=True)
    print(n,tokenizer.vocab_size,len(tokenizer));assert n>=tokenizer.vocab_size
    model=BertModel(BertConfig(vocab_size=n),add_pooling_layer=False)
    part.pop('embeddings.position_ids',None)
    model.load_state_dict(part)
    mlp=nn.Sequential(nn.Linear(768,640,bias=False),nn.GELU(),nn.Linear(640,512,bias=False))
    mlp.load_state_dict({k[10:]:v for k,v in state.items() if k.startswith('text.proj.')})
    ids=[k for k,v in load(BUNDLE/'book.json').items() if v['gross']]
    phrases={k:prompts(k) for k in ids}
    save(phrases,OUT/'biomed_prompts.json')
    device='cuda' if torch.cuda.is_available() else 'cpu'
    model.eval().to(device);mlp.eval().to(device)
    anchors={}
    for i in range(0,len(ids),16):
        keys=ids[i:i+16]
        inputs=tokenizer([p for k in keys for p in phrases[k]],return_tensors='pt',padding=True).to(device)
        z=mlp(model(**inputs).last_hidden_state[:,0]).cpu().numpy()
        v=norm(norm(z).reshape(len(keys),3,-1).mean(1))
        anchors.update(dict(zip(keys,v)))
    np.savez(CACHE/'biomed_text.npz',**anchors)
    print('BiomedCLIP text embeddings:',len(anchors))
if __name__=='__main__':run()
