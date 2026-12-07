from instagen.concepts.mindset import MindsetConcept
from instagen.concepts.news_magazine import NewsMagazineConcept
from instagen.concepts.factual import FactualConcept
from instagen.concepts.quiz import QuizConcept
from instagen.concepts.timeattack import TimeAttackConcept

REGISTRY = {
    NewsMagazineConcept.name: NewsMagazineConcept,
    MindsetConcept.name: MindsetConcept,
    FactualConcept.name: FactualConcept,
    QuizConcept.name: QuizConcept,
    TimeAttackConcept.name: TimeAttackConcept,
}


def concept_for(account, batch_dir=None, sample=False, log=print):
    return REGISTRY[account.concept](account, batch_dir=batch_dir, sample=sample, log=log)
