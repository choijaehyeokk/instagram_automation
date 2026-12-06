from instagen.concepts.mindset import MindsetConcept
from instagen.concepts.news_magazine import NewsMagazineConcept

REGISTRY = {
    NewsMagazineConcept.name: NewsMagazineConcept,
    MindsetConcept.name: MindsetConcept,
}


def concept_for(account, batch_dir=None, sample=False, log=print):
    return REGISTRY[account.concept](account, batch_dir=batch_dir, sample=sample, log=log)
